"""Single source of truth for all ticker lists.

Replaces the duplicated UNIVERSE, ALPHA_CANDIDATES, CORE_TICKERS,
SAFE_CORE_ETFS, SATELLITE_CANDIDATES lists scattered across the legacy bots.

All tickers are NSE-suffixed for yfinance (`.NS`). The Nifty 50 index ticker is
`^NSEI`; EUR/INR FX is `EURINR=X`; USD/INR is `USDINR=X`.
"""

from __future__ import annotations


# Index / FX helpers
NIFTY_INDEX = "^NSEI"
INDIA_VIX = "^INDIAVIX"      # NSE volatility index, gate for new entries
EUR_INR = "EURINR=X"
USD_INR = "USDINR=X"


# ---------------------------------------------------------------------------
# Core / Index ETFs (used as the safe "Core" bucket)
# ---------------------------------------------------------------------------
SAFE_CORE_ETFS: tuple[str, ...] = (
    "NIFTYBEES.NS",        # Nifty 50 ETF
    "JUNIORBEES.NS",       # Nifty Next 50 ETF
)

# Higher-yield ETFs / mega caps used by the dividend-snowball Core bucket
DIVIDEND_CORE: tuple[str, ...] = (
    "DIVOPPBEES.NS",       # Nifty Div Opp 50 ETF
    "CPSEETF.NS",          # CPSE ETF
    "ITC.NS",              # Mega-cap FMCG income payer
)


# ---------------------------------------------------------------------------
# Alpha / Momentum universe (used by fire_builder + swing backtest + paper trader)
# ---------------------------------------------------------------------------
ALPHA_CANDIDATES: tuple[str, ...] = (
    "TRENT.NS", "RELIANCE.NS", "VBL.NS", "BSE.NS", "CDSL.NS",
    "HAL.NS", "TATAPOWER.NS", "DIXON.NS", "BAJAJ-AUTO.NS",
    "BHARTIARTL.NS", "ADANIPOWER.NS", "LT.NS", "HDFCBANK.NS",
    "MOMOMENTUM.NS", "MID150BEES.NS", "TCS.NS",
)


# ---------------------------------------------------------------------------
# High-yield / dividend satellite candidates (dividend_bot)
# ---------------------------------------------------------------------------
DIVIDEND_SATELLITES: tuple[str, ...] = (
    # PSUs & Energy
    "COALINDIA.NS", "ONGC.NS", "NTPC.NS", "POWERGRID.NS", "GAIL.NS", "OIL.NS",
    # Finance & Infra
    "PFC.NS", "RECLTD.NS", "IRFC.NS", "HUDCO.NS",
    # IT services (mature payers)
    "TCS.NS", "HCLTECH.NS", "INFY.NS", "TECHM.NS",
    # Metals / Other
    "VEDL.NS", "HINDZINC.NS", "PETRONET.NS", "NMDC.NS",
)


# ---------------------------------------------------------------------------
# Full F&O-liquid universe (paper trader scans this; ~100 tickers)
# ---------------------------------------------------------------------------
FNO_UNIVERSE: tuple[str, ...] = (
    "RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "ITC.NS",
    "TCS.NS", "LT.NS", "KOTAKBANK.NS", "AXISBANK.NS", "SBIN.NS",
    "BHARTIARTL.NS", "BAJFINANCE.NS", "ASIANPAINT.NS", "MARUTI.NS",
    "SUNPHARMA.NS", "TITAN.NS", "ULTRACEMCO.NS", "TATAMOTORS.NS",
    "M&M.NS", "TATASTEEL.NS", "POWERGRID.NS", "NTPC.NS", "COALINDIA.NS",
    "ONGC.NS", "ZOMATO.NS", "TRENT.NS", "HAL.NS", "DIXON.NS", "BSE.NS",
    "CDSL.NS", "INDIGO.NS", "DLF.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS",
    "HINDALCO.NS", "ADANIENT.NS", "ADANIPORTS.NS", "APOLLOHOSP.NS",
    "BAJAJFINSV.NS", "BPCL.NS", "BRITANNIA.NS", "CIPLA.NS", "DIVISLAB.NS",
    "DRREDDY.NS", "GRASIM.NS", "HCLTECH.NS", "HDFCLIFE.NS", "HEROMOTOCO.NS",
    "HINDUNILVR.NS", "INDUSINDBK.NS", "JSWSTEEL.NS", "LTIM.NS", "NESTLEIND.NS",
    "TECHM.NS", "WIPRO.NS", "BEL.NS", "CHOLAFIN.NS", "PIDILITIND.NS",
    "SHREECEM.NS", "TATACONSUM.NS", "TVSMOTOR.NS", "AMBUJACEM.NS", "AUBANK.NS",
    "BANKBARODA.NS", "CANBK.NS", "CUMMINSIND.NS", "DABUR.NS", "ESCORTS.NS",
    "GAIL.NS", "GODREJCP.NS", "HAVELLS.NS", "ICICIPRULI.NS", "IRCTC.NS",
    "JUBLFOOD.NS", "LUPIN.NS", "MARICO.NS", "MUTHOOTFIN.NS", "NAUKRI.NS",
    "NMDC.NS", "PETRONET.NS", "PFC.NS", "PIIND.NS", "PNB.NS", "POLYCAB.NS",
    "RECLTD.NS", "SAIL.NS", "SIEMENS.NS", "SRF.NS", "TORNTPHARM.NS",
    "UPL.NS", "VEDL.NS", "VOLTAS.NS",
)


def all_required_tickers(*sources: tuple[str, ...]) -> list[str]:
    """De-duplicated union of multiple ticker tuples, preserving first-seen order."""
    seen: dict[str, None] = {}
    for src in sources:
        for t in src:
            seen.setdefault(t, None)
    return list(seen.keys())
