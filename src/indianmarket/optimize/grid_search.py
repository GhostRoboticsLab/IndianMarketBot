"""Grid search over SwingBacktestConfig parameters.

Consolidates legacy/optimize.py and legacy/optimize2.py. Both did the same
thing (sweep parameters, print results) just on different params. We expose
one runner; the CLI lets you pick what to sweep.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable

import pandas as pd

from ..core.backtest import run_swing_backtest
from ..core.models import BacktestResult, SwingBacktestConfig


# Parameters the user may sweep. Map name -> "field on SwingBacktestConfig".
SWEEPABLE: dict[str, str] = {
    "atr-mult":      "atr_multiplier",
    "time-stop":     "time_stop_days",
    "min-score":     "min_score",
    "risk-pct":      "risk_per_trade_pct",
    "max-capital":   "max_capital_per_trade_pct",
    "breadth":       "breadth_threshold",
    "max-positions": "max_positions",
}


def _frange(start: float, stop: float, step: float) -> list[float]:
    """Inclusive numeric range without numpy."""
    out, x = [], start
    while x <= stop + 1e-9:
        out.append(round(x, 6))
        x += step
    return out


def parse_range(spec: str) -> list[float]:
    """Parse 'start,stop,step' or 'a,b,c,d' into a list of floats/ints."""
    parts = [p.strip() for p in spec.split(",") if p.strip()]
    if len(parts) == 3 and all(_is_number(p) for p in parts):
        a, b, c = (float(p) for p in parts)
        return _frange(a, b, c)
    return [float(p) for p in parts]


def _is_number(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def run_grid(
    prices: dict[str, pd.DataFrame],
    nifty: pd.DataFrame,
    universe: list[str],
    *,
    base_cfg: SwingBacktestConfig = SwingBacktestConfig(),
    sweeps: dict[str, Iterable[float]],
) -> list[tuple[dict, BacktestResult]]:
    """Sweep multiple parameters in a cartesian product.

    Each sweep entry: name -> iterable of values. Returns one
    (params_dict, BacktestResult) per combination.
    """
    import itertools

    if not sweeps:
        return [({}, run_swing_backtest(prices, nifty, universe, base_cfg))]

    names = list(sweeps.keys())
    value_lists = [list(sweeps[n]) for n in names]

    out = []
    for combo in itertools.product(*value_lists):
        params = dict(zip(names, combo))
        cfg_kwargs = {}
        for sweep_name, value in params.items():
            field = SWEEPABLE.get(sweep_name)
            if field is None:
                raise ValueError(f"Unknown sweep param: {sweep_name}")
            current = getattr(base_cfg, field)
            cfg_kwargs[field] = type(current)(value) if isinstance(current, int) else value
        cfg = replace(base_cfg, **cfg_kwargs)
        result = run_swing_backtest(prices, nifty, universe, cfg)
        out.append((params, result))
    return out
