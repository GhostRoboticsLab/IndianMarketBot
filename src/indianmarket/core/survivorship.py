"""Point-in-time index membership — the foundation for survivorship-bias-free
backtests.

Today's hand-curated `universe.FNO_UNIVERSE` is biased: it contains companies
known to have survived to 2026. Backtesting against this universe makes the
strategy look better than it actually performed historically — losers were
silently excluded.

The fix is point-in-time membership: for each historical date, know which
tickers were members of the index back then. NSE publishes the index
weight files monthly; for serious backtests, ingest them into a CSV and
pass to the engine via `UniverseProvider(csv_path=...)`.

This module ships a *scaffold*, not an answer:
  - `UniverseProvider` loads a CSV with columns: date, ticker, index
  - `at_date(d)` returns the active tickers as-of d
  - With no CSV, it falls back to the current universe and logs a WARN once

CSV format (one row per (date, ticker, index) triple):
    date,ticker,index
    2020-04-01,TCS.NS,NIFTY200
    2020-04-01,INFY.NS,NIFTY200
    ...

When new constituents are added or removed, list the appropriate rows for
the date of the rebalance. The provider linearly forward-fills membership
between observation dates.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from ..universe import FNO_UNIVERSE


log = logging.getLogger("indianmarket.survivorship")
_WARNED = False


class UniverseProvider:
    """Resolve which tickers belong to an index at a given historical date.

    Args:
        csv_path: optional path to a constituents CSV (see module docstring).
        index_name: filter rows where `index == index_name`. Default 'NIFTY200'.
        fallback: tickers to return if no historical data is loaded. Defaults
            to the curated FNO universe (with a one-shot warning that
            survivorship bias is in play).
    """

    def __init__(
        self,
        csv_path: str | Path | None = None,
        *,
        index_name: str = "NIFTY200",
        fallback: tuple[str, ...] = FNO_UNIVERSE,
    ) -> None:
        self._index_name = index_name
        self._fallback = list(fallback)
        self._df: pd.DataFrame | None = None
        if csv_path is not None:
            self._load(Path(csv_path))

    def _load(self, path: Path) -> None:
        if not path.exists():
            log.warning("constituents CSV missing: %s — using fallback universe", path)
            return
        df = pd.read_csv(path)
        required = {"date", "ticker", "index"}
        missing = required - set(df.columns)
        if missing:
            raise ValueError(f"constituents CSV missing columns: {missing}")
        df = df[df["index"] == self._index_name].copy()
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df.sort_values("date")
        self._df = df
        log.info(
            "loaded %d (date, ticker) membership rows for %s from %s",
            len(df), self._index_name, path,
        )

    def at_date(self, d: date | datetime | str) -> list[str]:
        """Return the active ticker set as-of `d`.

        Carries forward the most recent membership snapshot at or before d.
        """
        if self._df is None or self._df.empty:
            self._warn_once()
            return list(self._fallback)

        if isinstance(d, str):
            d = pd.Timestamp(d).date()
        elif isinstance(d, datetime):
            d = d.date()

        # Find rows on or before d, take the most recent date observed
        recent = self._df[self._df["date"] <= d]
        if recent.empty:
            self._warn_once()
            return list(self._fallback)
        last_date = recent["date"].max()
        return sorted(set(recent[recent["date"] == last_date]["ticker"]))

    def _warn_once(self) -> None:
        global _WARNED
        if not _WARNED:
            log.warning(
                "UniverseProvider has no historical constituents data — "
                "backtest universe will be survivorship-biased. Ingest a CSV "
                "with monthly NIFTY200 constituents to fix.",
            )
            _WARNED = True

    @property
    def is_pit(self) -> bool:
        """True iff we have real point-in-time data loaded."""
        return self._df is not None and not self._df.empty


def write_sample_csv(path: str | Path) -> Path:
    """Emit a tiny example constituents CSV so users can see the format."""
    sample = pd.DataFrame([
        ("2020-04-01", "RELIANCE.NS",  "NIFTY200"),
        ("2020-04-01", "TCS.NS",       "NIFTY200"),
        ("2020-04-01", "HDFCBANK.NS",  "NIFTY200"),
        ("2020-04-01", "INFY.NS",      "NIFTY200"),
        ("2020-04-01", "YESBANK.NS",   "NIFTY200"),    # ←  historically present
        ("2021-04-01", "RELIANCE.NS",  "NIFTY200"),
        ("2021-04-01", "TCS.NS",       "NIFTY200"),
        ("2021-04-01", "HDFCBANK.NS",  "NIFTY200"),
        ("2021-04-01", "INFY.NS",      "NIFTY200"),
        # YESBANK dropped in 2020-Q3 — absent from 2021 snapshot
    ], columns=["date", "ticker", "index"])
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(p, index=False)
    return p
