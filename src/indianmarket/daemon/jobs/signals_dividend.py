"""Daily 16:00 IST: regenerate dividend-snowball recommendations.

Always runs (not market-hours gated) since it just publishes guidance — the
yield + payout filters don't need fresh intraday quotes.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from ...core.dividend import score_dividend
from ...data import yahoo
from ...data.store import record_signal, with_async_connection
from ...universe import DIVIDEND_CORE, DIVIDEND_SATELLITES


log = logging.getLogger("indianmarket.jobs.dividend")


async def scan_dividend() -> None:
    found = 0
    for tk in DIVIDEND_CORE:
        info = await _info(tk)
        hist = await yahoo.fetch_history_async(tk, period="1mo")
        if not info or hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        div_rate = info.get("dividendRate") or 0
        yield_pct = (div_rate / price * 100) if div_rate else 0.0
        record_signal(
            bot="dividend", action="BUY", ticker=tk, price=price,
            score=yield_pct, rationale="Dividend Core (equal-weight)",
        )
        found += 1

    for tk in DIVIDEND_SATELLITES:
        info = await _info(tk)
        hist = await yahoo.fetch_history_async(tk, period="1mo")
        if not info or hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        s = score_dividend(info, price, ticker=tk)
        if not s.passed:
            continue
        record_signal(
            bot="dividend", action="BUY", ticker=tk, price=price,
            score=s.score,
            rationale=f"Satellite (yield {s.yield_pct:.2f}%, score {s.score:.2f})",
        )
        found += 1

    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "signals_dividend",
             f"emitted {found} dividend BUY signals", "{}"),
        )
    log.info("signals_dividend: %d candidates", found)


async def _info(ticker: str) -> dict | None:
    """Async wrapper around yahoo.fetch_info_sync (no native async equivalent)."""
    import asyncio
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: yahoo.fetch_info_sync(ticker))
