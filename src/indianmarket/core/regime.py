"""Market regime detection.

Three orthogonal gates the entry layer should respect:
  1. nifty_regime() — bull/bear from Nifty 50 vs N-DMA
  2. market_breadth() — fraction of universe above its 50-DMA
  3. vix_gate() — block new entries when volatility is elevated

All three are pure: caller injects market data, we return booleans/strings.
"""

from __future__ import annotations

import pandas as pd

from .models import Regime


def nifty_regime(
    nifty_close: pd.Series,
    ts: pd.Timestamp | None = None,
    *,
    dma_window: int = 200,
) -> Regime:
    """Classify the market as 'bull' or 'bear' from Nifty vs its N-DMA.

    If `ts` is None, uses the last bar. If `ts` is given but absent from the
    index, ffill is applied (defends against weekends/holidays).
    """
    if nifty_close.empty:
        return "bull"           # fail-open: don't refuse trades if we have no data
    dma = nifty_close.rolling(window=dma_window).mean()

    if ts is None:
        price = nifty_close.iloc[-1]
        ma = dma.iloc[-1]
    else:
        price = nifty_close.reindex([ts], method="ffill").iloc[0]
        ma = dma.reindex([ts], method="ffill").iloc[0]

    if pd.isna(ma) or pd.isna(price):
        return "bull"
    return "bull" if price > ma else "bear"


def market_breadth(
    universe_close: pd.DataFrame,
    ts: pd.Timestamp | None = None,
    *,
    window: int = 50,
    threshold: float = 0.40,
) -> bool:
    """True iff >`threshold` fraction of the universe trades above its `window`-DMA.

    `universe_close` is a DataFrame indexed by date with one column per ticker
    (Close series for each). NaNs are ignored.
    """
    if universe_close.empty:
        return True
    dma = universe_close.rolling(window=window).mean()

    if ts is None:
        last_price = universe_close.iloc[-1]
        last_dma = dma.iloc[-1]
    else:
        last_price = universe_close.reindex([ts], method="ffill").iloc[0]
        last_dma = dma.reindex([ts], method="ffill").iloc[0]

    valid = last_price.notna() & last_dma.notna()
    if valid.sum() == 0:
        return True
    above = int((last_price[valid] > last_dma[valid]).sum())
    return bool((above / int(valid.sum())) >= threshold)


def vix_gate(
    vix_value: float | None,
    *,
    threshold: float = 25.0,
) -> tuple[bool, str]:
    """Return (allow_new_entries, reason).

    India VIX above ~25 historically marks fear spikes where swing strategies
    underperform (gap risk, wide bid-ask, chop). Above ~30 is panic.

    `vix_value` of None (no live VIX) returns (True, "no_data") — fail-open.
    """
    if vix_value is None:
        return True, "no_data"
    if vix_value > threshold:
        return False, f"VIX {vix_value:.1f} > {threshold:.0f} (volatility too high)"
    return True, f"VIX {vix_value:.1f} (calm)"
