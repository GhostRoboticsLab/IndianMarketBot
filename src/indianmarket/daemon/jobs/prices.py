"""Refresh OHLCV cache for the working universe during NSE hours.

Pulls the union of (FNO_UNIVERSE, ALPHA_CANDIDATES, SAFE_CORE_ETFS) every
configured tick interval and upserts into the `prices` table.

Job uses `@requires_market_open` to avoid hammering Yahoo when NSE is closed
(legacy bug #2 fix).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import pandas as pd

from ...data import yahoo
from ...data.market_calendar import requires_market_open
from ...data.store import with_async_connection
from ...universe import (
    ALPHA_CANDIDATES, EUR_INR, FNO_UNIVERSE, NIFTY_INDEX,
    SAFE_CORE_ETFS, USD_INR, all_required_tickers,
)


log = logging.getLogger("indianmarket.jobs.prices")


def _working_universe() -> list[str]:
    """The set of tickers we keep fresh prices for."""
    return all_required_tickers(
        FNO_UNIVERSE, ALPHA_CANDIDATES, SAFE_CORE_ETFS,
        (NIFTY_INDEX, EUR_INR, USD_INR),
    )


async def _upsert_prices(conn, ticker: str, df: pd.DataFrame) -> int:
    """Upsert rows from `df` into the prices table. Returns row count."""
    if df is None or df.empty:
        return 0
    now = datetime.now(timezone.utc)
    rows = 0
    for ts, row in df.iterrows():
        conn.execute(
            """INSERT OR REPLACE INTO prices
               (ticker, ts, open, high, low, close, volume, dividend,
                source, fetched_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'yahoo', ?)""",
            (
                ticker, ts.to_pydatetime(),
                float(row.get("Open", 0) or 0),
                float(row.get("High", 0) or 0),
                float(row.get("Low", 0) or 0),
                float(row.get("Close", 0) or 0),
                int(row.get("Volume", 0) or 0),
                float(row.get("Dividends", 0) or 0),
                now,
            ),
        )
        rows += 1
    return rows


@requires_market_open
async def refresh_prices_tick() -> None:
    """Pull 1-month windows for every ticker; cheap enough every 5 min."""
    tickers = _working_universe()
    log.info("prices_tick: refreshing %d tickers", len(tickers))
    total_rows = 0
    failures = 0
    async with with_async_connection() as conn:
        for t in tickers:
            df = await yahoo.fetch_history_async(t, period="1mo")
            if df is None:
                failures += 1
                continue
            total_rows += await _upsert_prices(conn, t, df.tail(5))
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "prices_tick",
             f"upserted {total_rows} price rows ({failures} failures)",
             "{}"),
        )
