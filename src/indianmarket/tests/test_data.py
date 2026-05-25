"""Tests for the data layer (market calendar + cache + universe).

We do NOT exercise yahoo.* against the live network here — those calls are
covered by integration tests in C14.
"""

from __future__ import annotations

import time
from datetime import datetime

import pytz

from indianmarket.data.cache import TTLCache
from indianmarket.data.market_calendar import IST, is_open, is_trading_day
from indianmarket.universe import (
    ALPHA_CANDIDATES,
    DIVIDEND_CORE,
    DIVIDEND_SATELLITES,
    FNO_UNIVERSE,
    SAFE_CORE_ETFS,
    all_required_tickers,
)


# --- universe ---------------------------------------------------------------

def test_universe_lists_nonempty_and_unique():
    for src in (SAFE_CORE_ETFS, ALPHA_CANDIDATES, DIVIDEND_CORE,
                DIVIDEND_SATELLITES, FNO_UNIVERSE):
        assert len(src) > 0
        assert len(src) == len(set(src)), f"duplicate ticker in {src}"


def test_all_tickers_end_with_ns_suffix():
    for t in FNO_UNIVERSE + ALPHA_CANDIDATES + SAFE_CORE_ETFS:
        assert t.endswith(".NS"), f"non-NS ticker: {t}"


def test_all_required_dedupes_across_sources():
    merged = all_required_tickers(SAFE_CORE_ETFS, ALPHA_CANDIDATES)
    assert len(merged) == len(set(merged))
    assert "NIFTYBEES.NS" in merged
    assert "TRENT.NS" in merged


# --- market_calendar --------------------------------------------------------

def test_market_open_during_session():
    # Tuesday 2024-06-04 11:00 IST — a normal trading day.
    ts = IST.localize(datetime(2024, 6, 4, 11, 0))
    assert is_open(ts)


def test_market_closed_on_weekend():
    # Saturday 2024-06-08
    ts = IST.localize(datetime(2024, 6, 8, 11, 0))
    assert not is_open(ts)


def test_market_closed_outside_hours():
    # Tuesday 2024-06-04 18:00 IST — after close.
    ts = IST.localize(datetime(2024, 6, 4, 18, 0))
    assert not is_open(ts)


def test_market_closed_on_holiday():
    # Republic Day 2024 is in the holiday list.
    ts = IST.localize(datetime(2024, 1, 26, 11, 0))
    assert not is_open(ts)


def test_is_trading_day_ignores_time():
    ts_morning = IST.localize(datetime(2024, 6, 4, 1, 0))
    ts_night = IST.localize(datetime(2024, 6, 4, 23, 0))
    assert is_trading_day(ts_morning)
    assert is_trading_day(ts_night)


def test_naive_datetime_treated_as_ist():
    ts = datetime(2024, 6, 4, 11, 0)         # naive
    assert is_open(ts)


# --- TTL cache --------------------------------------------------------------

def test_cache_returns_value_within_ttl():
    c = TTLCache(ttl_seconds=10)
    c.set("k", "v")
    assert c.get("k") == "v"


def test_cache_expires_after_ttl():
    c = TTLCache(ttl_seconds=0.01)
    c.set("k", "v")
    time.sleep(0.02)
    assert c.get("k") is None


def test_cache_invalidate_specific_key():
    c = TTLCache(ttl_seconds=10)
    c.set("a", 1); c.set("b", 2)
    c.invalidate("a")
    assert c.get("a") is None
    assert c.get("b") == 2


def test_cache_invalidate_all():
    c = TTLCache(ttl_seconds=10)
    c.set("a", 1); c.set("b", 2)
    c.invalidate()
    assert c.get("a") is None and c.get("b") is None
