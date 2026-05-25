"""Monthly SIP refill — deposits EUR-converted cash into paper_trader.

Fires on the last NSE trading day of each month at 09:30 IST.

Fixes legacy paper_trader bug #1: no cash refill -> underinvestment drift
over time.

Cash is tracked in the `metadata` table under key `paper_cash` (INR).
"""

from __future__ import annotations

import calendar
import logging
from datetime import datetime, timezone

from ...config import load_config
from ...data import yahoo
from ...data.market_calendar import IST, is_trading_day
from ...data.store import (
    get_metadata, set_metadata, with_async_connection,
)


log = logging.getLogger("indianmarket.jobs.monthly_sip")


def _is_last_trading_day_of_month(now_ist: datetime | None = None) -> bool:
    now = now_ist or datetime.now(IST)
    if not is_trading_day(now):
        return False
    _, last_day = calendar.monthrange(now.year, now.month)
    # Check every day from tomorrow to month-end — if any is a trading day,
    # we are NOT the last one.
    for d in range(now.day + 1, last_day + 1):
        candidate = now.replace(day=d)
        if is_trading_day(candidate):
            return False
    return True


async def deposit_monthly_sip(*, force: bool = False) -> float:
    """Top up paper_cash with the configured EUR SIP, converted to INR.

    Returns the INR amount deposited (0 if we're not on the last NSE day).
    """
    if not (force or _is_last_trading_day_of_month()):
        return 0.0

    cfg = load_config()
    sip_eur = cfg["sip"]["amount_eur"]
    _, eur_inr = await yahoo.fetch_fx_rates_async(
        fallback_usd_inr=cfg["fx"]["usd_inr_fallback"],
        fallback_eur_inr=cfg["fx"]["eur_inr_fallback"],
    )
    deposit_inr = sip_eur * eur_inr

    current_cash = float(get_metadata("paper_cash", default=0.0) or 0.0)
    new_cash = current_cash + deposit_inr
    set_metadata("paper_cash", new_cash)

    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                datetime.now(timezone.utc), "INFO", "monthly_sip",
                f"Deposited €{sip_eur:,.2f} = ₹{deposit_inr:,.2f} "
                f"@ FX {eur_inr:.2f}",
                _payload({"deposit_inr": deposit_inr, "eur_inr": eur_inr,
                          "new_cash": new_cash}),
            ),
        )
    log.info("monthly_sip: deposited ₹%.2f (cash now ₹%.2f)", deposit_inr, new_cash)
    return deposit_inr


def _payload(d: dict) -> str:
    import json
    return json.dumps(d)
