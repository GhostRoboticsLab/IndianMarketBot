"""Risk and execution constants used across the strategy / daemon / UI.

Defaults are mirrored in `config/default.toml`. Loading at runtime should go
through `indianmarket.config.load_config()` — this module is a convenience
import for places that want plain literals (e.g., tests).
"""

from __future__ import annotations


# Position sizing
MAX_POSITIONS = 10
RISK_PER_TRADE_PCT = 0.01           # risk 1% of equity per trade
MAX_CAPITAL_PER_TRADE_PCT = 0.20    # never allocate >20% of equity to one position
ATR_MULTIPLIER = 2.5                # trailing stop = close - 2.5 * ATR
TIME_STOP_DAYS = 20                 # exit any position held >= this many days

# Execution costs (round-trip)
TAX_SLIPPAGE_PCT = 0.002

# Swing entry filter
SWING_MIN_SCORE = 4
SWING_MAX_RISK_PCT = 0.15           # skip setups where stop > 15% from entry

# Regime / breadth / volatility
BREADTH_THRESHOLD = 0.40            # >40% of universe above 50-DMA for bull breadth
BREADTH_WINDOW = 50
VIX_BLOCK_THRESHOLD = 25.0          # India VIX above this -> no new entries

# Correlation / sector caps
MAX_SECTOR_PCT = 0.30               # max net exposure to a single sector

# Allocation (bull / bear core-alpha split)
BULL_CORE_PCT, BULL_ALPHA_PCT = 0.40, 0.60
BEAR_CORE_PCT, BEAR_ALPHA_PCT = 0.80, 0.20

# FX fallbacks if Yahoo refuses to talk
FX_USD_INR_FALLBACK = 83.0
FX_EUR_INR_FALLBACK = 90.0
