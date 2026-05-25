"""Tests for run_walkforward_swing."""

from __future__ import annotations

import numpy as np
import pandas as pd

from indianmarket.core.backtest import run_walkforward_swing
from indianmarket.core.models import SwingBacktestConfig


def _ohlcv(start: float, end: float, n: int, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    base = np.linspace(start, end, n) + rng.normal(0, 0.5, n)
    idx = pd.date_range("2022-01-03", periods=n, freq="B")
    return pd.DataFrame({
        "Open": base * 0.999, "High": base * 1.012, "Low": base * 0.988,
        "Close": base, "Volume": rng.integers(800_000, 1_200_000, n),
        "Dividends": 0.0,
    }, index=idx)


def _nifty(n: int = 600) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    log_r = rng.normal(np.log(1.10) / 252, 0.01, n)
    close = 20_000 * np.exp(np.cumsum(log_r))
    idx = pd.date_range("2022-01-03", periods=n, freq="B")
    return pd.DataFrame({"Open": close, "High": close * 1.005,
                         "Low": close * 0.995, "Close": close, "Volume": 0},
                        index=idx)


def test_walkforward_returns_n_windows():
    n = 500
    nifty = _nifty(n)
    prices = {"A.NS": _ohlcv(100, 200, n, seed=1),
              "B.NS": _ohlcv(200, 320, n, seed=2)}
    cfg = SwingBacktestConfig(years=2, initial_capital=1_000_000)
    out = run_walkforward_swing(
        prices, nifty, ["A.NS", "B.NS"], cfg, n_windows=4,
    )
    assert len(out) == 4
    for start, end, result in out:
        assert start <= end
        assert result.total_invested == cfg.initial_capital


def test_walkforward_with_tiny_data_falls_back_to_single_window():
    n = 30
    nifty = _nifty(n)
    prices = {"A.NS": _ohlcv(100, 110, n, seed=1)}
    cfg = SwingBacktestConfig(years=1, initial_capital=500_000)
    out = run_walkforward_swing(prices, nifty, ["A.NS"], cfg, n_windows=5)
    # Should fall back to one run rather than create 5 useless tiny windows.
    assert len(out) == 1


def test_walkforward_each_window_independent_capital():
    """Each window starts at initial_capital (independent samples, not compounding)."""
    n = 400
    nifty = _nifty(n)
    prices = {"T.NS": _ohlcv(100, 200, n, seed=3)}
    cfg = SwingBacktestConfig(years=1, initial_capital=750_000)
    out = run_walkforward_swing(prices, nifty, ["T.NS"], cfg, n_windows=3)
    assert all(r.total_invested == 750_000 for _, _, r in out)
