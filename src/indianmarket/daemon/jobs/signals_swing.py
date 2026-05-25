"""Daily 15:25 IST: scan the F&O universe for V4.0 swing setups.

Pure strategy lives in core.swing.swing_setup. This job:
  1. Pulls 1-year history for every ticker (async, throttled).
  2. Evaluates setups via core.swing.
  3. Records BUY signals into the `signals` table.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from ...core.swing import swing_setup
from ...data import yahoo
from ...data.market_calendar import requires_market_open
from ...data.store import record_signal, with_async_connection
from ...universe import FNO_UNIVERSE, NIFTY_INDEX


log = logging.getLogger("indianmarket.jobs.swing")


@requires_market_open
async def scan_swing_setups() -> None:
    nifty = await yahoo.fetch_history_async(NIFTY_INDEX, period="6mo")
    nifty_close = nifty["Close"] if nifty is not None and not nifty.empty else None

    found = 0
    for t in FNO_UNIVERSE:
        hist = await yahoo.fetch_history_async(t, period="1y")
        if hist is None or hist.empty:
            continue
        hist.name = t
        setup = swing_setup(hist, nifty_close=nifty_close, rr_target=2.5)
        if setup is None:
            continue
        record_signal(
            bot="swing", action="BUY", ticker=setup.ticker, price=setup.price,
            score=setup.score, stop_loss=setup.stop_loss, target=setup.target,
            rationale=", ".join(setup.triggers),
            payload={
                "atr": setup.atr, "risk_per_share": setup.risk_per_share,
            },
        )
        found += 1

    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "signals_swing",
             f"emitted {found} swing BUY signals", "{}"),
        )
    log.info("signals_swing: %d setups", found)
