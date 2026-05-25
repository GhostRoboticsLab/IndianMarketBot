"""yfinance wrapper — the ONLY module that imports yfinance.

Synchronous helpers for CLI use; async wrappers for the daemon. Both share
a timeout + exponential-backoff retry policy so a slow Yahoo call can't hang
the dashboard (addresses legacy paper_trader bug #4).

Anywhere callers need price/dividend data, they go through here.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import os
import sys
import time as _time
from typing import Any

import pandas as pd
import yfinance as yf


log = logging.getLogger("indianmarket.yahoo")


# ---------------------------------------------------------------------------
# Output suppression (yfinance is chatty by default)
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _suppress_stdio():
    """Silence yfinance noise on stdout/stderr."""
    new_out, new_err = io.StringIO(), io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = new_out, new_err
    try:
        yield
    finally:
        sys.stdout, sys.stderr = old_out, old_err


# ---------------------------------------------------------------------------
# Fault injection (for tests / chaos)
# ---------------------------------------------------------------------------

def _fault_inject() -> str | None:
    """Read IMBOT_YAHOO_FAULT_INJECT for testing.

    Values:
        "hang"  — sleep forever (exercise timeout path)
        "raise" — raise RuntimeError (exercise retry path)
        None    — no fault, normal behaviour
    """
    return os.environ.get("IMBOT_YAHOO_FAULT_INJECT") or None


# ---------------------------------------------------------------------------
# Sync wrappers (for CLI; no event loop required)
# ---------------------------------------------------------------------------

def _clean_history(df: pd.DataFrame | None) -> pd.DataFrame | None:
    """Drop trailing NaN-Close rows that Yahoo emits for the in-progress bar.

    Yahoo often returns today's row with NaN OHLC during open hours (the bar
    hasn't been finalized). Without this, every `iloc[-1]` downstream gets a
    NaN price and `int(qty // NaN)` blows up.
    """
    if df is None or df.empty:
        return df
    df = df.dropna(subset=["Close"])
    return df if not df.empty else None


def fetch_history_sync(
    ticker: str,
    *,
    period: str = "1y",
    start: str | None = None,
    end: str | None = None,
    retries: int = 3,
    timeout_sec: float = 10.0,
    backoff_base_sec: float = 1.0,
) -> pd.DataFrame | None:
    """Fetch OHLCV history for a single ticker. Returns None on terminal failure.

    Honours retry/backoff. Does NOT enforce timeout_sec in sync mode (yfinance
    has no native timeout knob) — callers wanting timeouts should use
    `fetch_history_async`. timeout_sec is accepted for parity.
    """
    last_err: BaseException | None = None
    for attempt in range(retries):
        try:
            if _fault_inject() == "raise":
                raise RuntimeError("fault_inject=raise")
            if _fault_inject() == "hang":
                _time.sleep(timeout_sec + 5)
            with _suppress_stdio():
                tk = yf.Ticker(ticker)
                if start or end:
                    df = tk.history(start=start, end=end)
                else:
                    df = tk.history(period=period)
            return _clean_history(df)
        except Exception as e:
            last_err = e
            log.warning("yahoo fetch_history %s attempt %d failed: %s", ticker, attempt + 1, e)
            _time.sleep(backoff_base_sec * (2 ** attempt))
    log.error("yahoo fetch_history %s gave up: %s", ticker, last_err)
    return None


def fetch_info_sync(
    ticker: str,
    *,
    retries: int = 3,
    timeout_sec: float = 10.0,
    backoff_base_sec: float = 1.0,
) -> dict[str, Any] | None:
    """Fetch the yfinance Ticker.info dict (PE, dividend yield, beta, etc)."""
    last_err: BaseException | None = None
    for attempt in range(retries):
        try:
            if _fault_inject() == "raise":
                raise RuntimeError("fault_inject=raise")
            with _suppress_stdio():
                info = yf.Ticker(ticker).info
            return dict(info) if info else None
        except Exception as e:
            last_err = e
            log.warning("yahoo fetch_info %s attempt %d failed: %s", ticker, attempt + 1, e)
            _time.sleep(backoff_base_sec * (2 ** attempt))
    log.error("yahoo fetch_info %s gave up: %s", ticker, last_err)
    return None


def fetch_fx_rates_sync(
    *,
    fallback_usd_inr: float = 83.0,
    fallback_eur_inr: float = 90.0,
) -> tuple[float, float]:
    """Return (USD/INR, EUR/INR) live rates. Fallbacks on failure."""
    try:
        with _suppress_stdio():
            usd = yf.Ticker("USDINR=X").info
            eur = yf.Ticker("EURINR=X").info
        usd_inr = usd.get("regularMarketPrice") or usd.get("currentPrice") or fallback_usd_inr
        eur_inr = eur.get("regularMarketPrice") or eur.get("currentPrice") or fallback_eur_inr
        return float(usd_inr), float(eur_inr)
    except Exception as e:
        log.warning("FX fetch fell back to defaults: %s", e)
        return fallback_usd_inr, fallback_eur_inr


# ---------------------------------------------------------------------------
# Async wrappers (used by daemon)
# ---------------------------------------------------------------------------

async def fetch_history_async(
    ticker: str,
    *,
    period: str = "1y",
    start: str | None = None,
    end: str | None = None,
    retries: int = 3,
    timeout_sec: float = 10.0,
    backoff_base_sec: float = 1.0,
) -> pd.DataFrame | None:
    """Async equivalent of fetch_history_sync, with hard timeout per attempt."""
    loop = asyncio.get_running_loop()
    last_err: BaseException | None = None

    def _do_fetch():
        if _fault_inject() == "raise":
            raise RuntimeError("fault_inject=raise")
        if _fault_inject() == "hang":
            _time.sleep(timeout_sec + 5)
        with _suppress_stdio():
            tk = yf.Ticker(ticker)
            if start or end:
                return tk.history(start=start, end=end)
            return tk.history(period=period)

    for attempt in range(retries):
        try:
            df = await asyncio.wait_for(
                loop.run_in_executor(None, _do_fetch),
                timeout=timeout_sec,
            )
            return _clean_history(df)
        except asyncio.TimeoutError as e:
            last_err = e
            log.warning("yahoo history %s timed out (attempt %d)", ticker, attempt + 1)
        except Exception as e:
            last_err = e
            log.warning("yahoo history %s attempt %d failed: %s", ticker, attempt + 1, e)

        await asyncio.sleep(backoff_base_sec * (2 ** attempt))

    log.error("yahoo history %s gave up: %s", ticker, last_err)
    return None


async def fetch_quotes_async(
    tickers: list[str],
    *,
    retries: int = 3,
    timeout_sec: float = 10.0,
    backoff_base_sec: float = 1.0,
) -> dict[str, float]:
    """Fetch last-close prices for many tickers in one call. Missing tickers
    are absent from the returned dict (not None)."""
    loop = asyncio.get_running_loop()

    def _do_fetch():
        with _suppress_stdio():
            df = yf.download(
                tickers=" ".join(tickers),
                period="1d",
                progress=False,
                threads=True,
                group_by="ticker",
            )
        out: dict[str, float] = {}
        if df is None or df.empty:
            return out
        # Single-ticker shortcut
        if len(tickers) == 1:
            t = tickers[0]
            try:
                out[t] = float(df["Close"].iloc[-1])
            except Exception:
                pass
            return out
        for t in tickers:
            try:
                price = float(df[t]["Close"].iloc[-1])
                out[t] = price
            except Exception:
                continue
        return out

    last_err: BaseException | None = None
    for attempt in range(retries):
        try:
            return await asyncio.wait_for(
                loop.run_in_executor(None, _do_fetch),
                timeout=timeout_sec,
            )
        except asyncio.TimeoutError as e:
            last_err = e
        except Exception as e:
            last_err = e
        await asyncio.sleep(backoff_base_sec * (2 ** attempt))
    log.error("yahoo quotes gave up: %s", last_err)
    return {}


async def fetch_fx_rates_async(
    *,
    fallback_usd_inr: float = 83.0,
    fallback_eur_inr: float = 90.0,
    timeout_sec: float = 10.0,
) -> tuple[float, float]:
    """Async FX fetch with timeout fallback."""
    loop = asyncio.get_running_loop()
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: fetch_fx_rates_sync(
                    fallback_usd_inr=fallback_usd_inr,
                    fallback_eur_inr=fallback_eur_inr,
                ),
            ),
            timeout=timeout_sec,
        )
    except asyncio.TimeoutError:
        log.warning("FX async fetch timed out")
        return fallback_usd_inr, fallback_eur_inr
