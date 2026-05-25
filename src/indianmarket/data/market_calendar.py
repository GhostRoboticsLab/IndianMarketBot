"""NSE trading calendar + a `requires_market_open` async decorator.

Replaces ad-hoc weekday/time checks scattered across the legacy bots.
Holiday list is best-effort and intentionally hardcoded — the daemon falls
back to "open if weekday + within hours" if a date isn't in the table.

The decorator helps every job that mutates trading state guard itself
(addresses legacy paper_trader bug #2: gate display only, not decisions).
"""

from __future__ import annotations

import functools
import logging
from datetime import datetime, time
from typing import Awaitable, Callable

import pytz


IST = pytz.timezone("Asia/Kolkata")
OPEN_TIME = time(9, 15)
CLOSE_TIME = time(15, 30)


# NSE holidays (partial — extend yearly). Format: YYYY-MM-DD.
NSE_HOLIDAYS: set[str] = {
    # 2024
    "2024-01-26", "2024-03-08", "2024-03-25", "2024-03-29", "2024-04-11",
    "2024-04-17", "2024-05-01", "2024-05-20", "2024-06-17", "2024-07-17",
    "2024-08-15", "2024-10-02", "2024-11-01", "2024-11-15", "2024-12-25",
    # 2025
    "2025-02-26", "2025-03-14", "2025-03-31", "2025-04-10", "2025-04-14",
    "2025-04-18", "2025-05-01", "2025-08-15", "2025-08-27", "2025-10-02",
    "2025-10-21", "2025-10-22", "2025-11-05", "2025-12-25",
    # 2026
    "2026-01-26", "2026-03-03", "2026-03-19", "2026-04-03", "2026-04-14",
    "2026-05-01", "2026-08-15", "2026-10-02", "2026-12-25",
}


def is_open(ts: datetime | None = None) -> bool:
    """True iff `ts` falls inside an NSE trading session.

    If ts is naive, it's treated as IST. If timezone-aware, it's converted.
    """
    ts = ts or datetime.now(tz=IST)
    if ts.tzinfo is None:
        ts = IST.localize(ts)
    else:
        ts = ts.astimezone(IST)

    if ts.weekday() >= 5:                # Sat/Sun
        return False
    if ts.date().isoformat() in NSE_HOLIDAYS:
        return False
    return OPEN_TIME <= ts.time() <= CLOSE_TIME


def is_trading_day(ts: datetime) -> bool:
    """True iff the date is a trading day (ignores time-of-day)."""
    if ts.tzinfo is None:
        ts = IST.localize(ts)
    else:
        ts = ts.astimezone(IST)
    if ts.weekday() >= 5:
        return False
    return ts.date().isoformat() not in NSE_HOLIDAYS


def requires_market_open(fn: Callable[..., Awaitable]):
    """Decorator: skip an async job (log+return None) if NSE is closed."""

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        if not is_open():
            logging.getLogger("indianmarket.market_calendar").debug(
                "Skipping %s — NSE closed", fn.__name__,
            )
            return None
        return await fn(*args, **kwargs)

    return wrapper
