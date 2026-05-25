"""In-memory TTL cache for yahoo responses.

A thin wrapper around `data.yahoo.*` that avoids hammering Yahoo when the same
ticker is requested repeatedly within the TTL window. The daemon uses this to
deduplicate cross-job requests in a single tick.

For persistent caching across daemon restarts, see the `prices` table in
DuckDB (commit C07).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import pandas as pd

from . import yahoo


@dataclass
class _Entry:
    value: Any
    expires_at: float


class TTLCache:
    """Tiny TTL cache. Not thread-safe; daemon uses one event loop."""

    def __init__(self, ttl_seconds: float = 300.0) -> None:
        self._ttl = ttl_seconds
        self._store: dict[str, _Entry] = {}

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if time.time() >= entry.expires_at:
            self._store.pop(key, None)
            return None
        return entry.value

    def set(self, key: str, value: Any) -> None:
        self._store[key] = _Entry(value=value, expires_at=time.time() + self._ttl)

    def invalidate(self, key: str | None = None) -> None:
        if key is None:
            self._store.clear()
        else:
            self._store.pop(key, None)


# ---------------------------------------------------------------------------
# Cached fetchers
# ---------------------------------------------------------------------------

_history_cache = TTLCache(ttl_seconds=300.0)     # 5-min TTL for OHLCV
_info_cache = TTLCache(ttl_seconds=3600.0)       # 1-hour TTL for slow-moving info dicts
_fx_cache = TTLCache(ttl_seconds=600.0)          # 10-min TTL for FX


def cached_history(ticker: str, period: str = "1y") -> pd.DataFrame | None:
    key = f"hist:{ticker}:{period}"
    cached = _history_cache.get(key)
    if cached is not None:
        return cached
    df = yahoo.fetch_history_sync(ticker, period=period)
    if df is not None:
        _history_cache.set(key, df)
    return df


def cached_info(ticker: str) -> dict[str, Any] | None:
    key = f"info:{ticker}"
    cached = _info_cache.get(key)
    if cached is not None:
        return cached
    info = yahoo.fetch_info_sync(ticker)
    if info is not None:
        _info_cache.set(key, info)
    return info


def cached_fx(usd_fallback: float = 83.0, eur_fallback: float = 90.0) -> tuple[float, float]:
    key = "fx:USDINR-EURINR"
    cached = _fx_cache.get(key)
    if cached is not None:
        return cached
    rates = yahoo.fetch_fx_rates_sync(
        fallback_usd_inr=usd_fallback, fallback_eur_inr=eur_fallback,
    )
    _fx_cache.set(key, rates)
    return rates


def reset_caches() -> None:
    _history_cache.invalidate()
    _info_cache.invalidate()
    _fx_cache.invalidate()
