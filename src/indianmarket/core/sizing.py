"""Allocation splits and position sizing.

Replaces 3× hard-coded 40/60 vs 80/20 splits and the ATR-based sizing math
duplicated between:
    legacy/paper_trader.py:467-478
    legacy/swing_backtest.py:299-311
    legacy/fire_builder_bot.py:106-111
    legacy/dividend_bot.py:102-104
    legacy/backtest.py:142-147

Also exposes `check_sector_exposure` for correlation-aware sizing — refuses
new entries that would push net exposure to a single sector above a cap,
so we don't dump 1% risk on three correlated bank stocks.
"""

from __future__ import annotations

from .models import Allocation, Regime
from ..sectors import sector_of


def allocation_split(
    budget: float,
    regime: Regime,
    *,
    bull_core: float = 0.40,
    bull_alpha: float = 0.60,
    bear_core: float = 0.80,
    bear_alpha: float = 0.20,
) -> Allocation:
    """Bull-or-bear core/alpha split. Percentages must sum to 1.0 per side."""
    if regime == "bull":
        core_pct, alpha_pct = bull_core, bull_alpha
    else:
        core_pct, alpha_pct = bear_core, bear_alpha
    return Allocation(
        core_inr=budget * core_pct,
        alpha_inr=budget * alpha_pct,
        core_pct=core_pct,
        alpha_pct=alpha_pct,
        regime=regime,
    )


def apply_position_sizing(
    equity: float,
    risk_per_share: float,
    price: float,
    *,
    risk_pct: float = 0.01,
    max_capital_pct: float = 0.20,
) -> int:
    """Compute share quantity for a target risk budget.

    Risks `risk_pct` of equity (default 1%) by sizing so that
    `qty * risk_per_share == equity * risk_pct`. Cap at `max_capital_pct` of
    equity (default 20%) so a low-volatility position can't blow position limits.

    Returns 0 if any input is unusable (e.g. zero risk-per-share, negative price).
    """
    if equity <= 0 or price <= 0 or risk_per_share <= 0:
        return 0

    risk_budget = equity * risk_pct
    optimal_qty = int(risk_budget // risk_per_share)
    if optimal_qty <= 0:
        return 0

    capital_cap = equity * max_capital_pct
    if optimal_qty * price > capital_cap:
        optimal_qty = int(capital_cap // price)

    return max(optimal_qty, 0)


def check_sector_exposure(
    ticker: str,
    *,
    proposed_cost: float,
    equity: float,
    open_positions: dict[str, float],
    max_sector_pct: float = 0.30,
) -> tuple[bool, str]:
    """Return (allow, reason). Allow iff adding `proposed_cost` to `ticker`'s
    sector would keep that sector ≤ `max_sector_pct` of `equity`.

    `open_positions` maps ticker → current INR market value of that position.
    """
    if equity <= 0:
        return False, "non-positive equity"
    target_sector = sector_of(ticker)
    existing_in_sector = sum(
        val for tk, val in open_positions.items() if sector_of(tk) == target_sector
    )
    projected = existing_in_sector + proposed_cost
    cap = equity * max_sector_pct
    if projected > cap:
        pct = (projected / equity) * 100
        return False, (
            f"sector cap: {target_sector} would be {pct:.1f}% of equity "
            f"(cap {max_sector_pct * 100:.0f}%)"
        )
    return True, target_sector


def sector_exposure(
    open_positions: dict[str, float],
) -> dict[str, float]:
    """Aggregate {ticker: INR value} into {sector: INR value}.

    Convenience for the UI allocation donut. Buckets unknown tickers into
    'Unclassified'.
    """
    out: dict[str, float] = {}
    for tk, val in open_positions.items():
        s = sector_of(tk)
        out[s] = out.get(s, 0.0) + val
    return out
