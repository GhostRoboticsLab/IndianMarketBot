"""Sector taxonomy for NSE tickers.

A flat ticker -> sector map. Lets the risk layer cap exposure per sector so
the algo doesn't drop 1% risk on three correlated bank stocks. Also feeds
the dashboard allocation donut and treemap.

This is hand-curated from NSE's published sectoral indices and refreshed
infrequently. If you add a ticker to `universe.py`, add it here too — an
unmapped ticker defaults to "Unclassified" which behaves as its own bucket.
"""

from __future__ import annotations


_RAW = {
    # IT services
    "IT": ("TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS", "LTIM.NS"),
    # Banking — public + private
    "Banking": ("HDFCBANK.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS",
                "SBIN.NS", "INDUSINDBK.NS", "AUBANK.NS", "BANKBARODA.NS",
                "CANBK.NS", "PNB.NS"),
    # Non-bank finance + insurance
    "Finance": ("BAJFINANCE.NS", "BAJAJFINSV.NS", "CHOLAFIN.NS", "MUTHOOTFIN.NS",
                "PFC.NS", "RECLTD.NS", "HUDCO.NS", "IRFC.NS",
                "HDFCLIFE.NS", "ICICIPRULI.NS", "BSE.NS", "CDSL.NS"),
    # FMCG / staples
    "FMCG": ("ITC.NS", "HINDUNILVR.NS", "NESTLEIND.NS", "BRITANNIA.NS",
             "DABUR.NS", "GODREJCP.NS", "MARICO.NS", "TATACONSUM.NS",
             "VBL.NS"),
    # Auto + auto-components
    "Auto": ("MARUTI.NS", "TATAMOTORS.NS", "BAJAJ-AUTO.NS", "EICHERMOT.NS",
             "HEROMOTOCO.NS", "TVSMOTOR.NS", "ESCORTS.NS"),
    # Pharma + healthcare
    "Pharma": ("SUNPHARMA.NS", "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS",
               "LUPIN.NS", "TORNTPHARM.NS", "APOLLOHOSP.NS"),
    # Metals + mining
    "Metals": ("TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "VEDL.NS",
               "NMDC.NS", "SAIL.NS", "HINDZINC.NS"),
    # Energy + oil & gas
    "Energy": ("RELIANCE.NS", "ONGC.NS", "BPCL.NS", "GAIL.NS", "OIL.NS",
               "PETRONET.NS", "COALINDIA.NS"),
    # Utilities / power
    "Utilities": ("NTPC.NS", "POWERGRID.NS", "TATAPOWER.NS", "ADANIPOWER.NS"),
    # Cement + materials
    "Cement": ("ULTRACEMCO.NS", "GRASIM.NS", "AMBUJACEM.NS", "SHREECEM.NS"),
    # Capital goods + defence
    "CapGoods": ("LT.NS", "SIEMENS.NS", "BEL.NS", "HAL.NS", "CUMMINSIND.NS"),
    # Consumer discretionary / retail
    "Discretionary": ("TRENT.NS", "TITAN.NS", "DIXON.NS", "ZOMATO.NS",
                      "JUBLFOOD.NS", "NAUKRI.NS", "IRCTC.NS"),
    # Telecom
    "Telecom": ("BHARTIARTL.NS",),
    # Realty
    "Realty": ("DLF.NS",),
    # Chemicals + paints
    "Chemicals": ("PIDILITIND.NS", "SRF.NS", "PIIND.NS", "UPL.NS",
                  "ASIANPAINT.NS"),
    # Transport + infra
    "Transport": ("INDIGO.NS", "ADANIPORTS.NS"),
    # Misc large-caps
    "Diversified": ("ADANIENT.NS", "M&M.NS", "MID150BEES.NS",
                    "MOMOMENTUM.NS"),
    # Index / dividend ETFs
    "ETF-Core": ("NIFTYBEES.NS", "JUNIORBEES.NS", "DIVOPPBEES.NS",
                 "CPSEETF.NS"),
    # Consumer goods (overlap with FMCG/discretionary but split for clarity)
    "ConsumerGoods": ("HAVELLS.NS", "POLYCAB.NS", "VOLTAS.NS"),
}


def _build_ticker_to_sector() -> dict[str, str]:
    out: dict[str, str] = {}
    for sector, tickers in _RAW.items():
        for t in tickers:
            out[t] = sector
    return out


TICKER_TO_SECTOR: dict[str, str] = _build_ticker_to_sector()


def sector_of(ticker: str) -> str:
    """Return the sector for `ticker`. Unknown -> 'Unclassified'."""
    return TICKER_TO_SECTOR.get(ticker, "Unclassified")


def all_sectors() -> list[str]:
    return sorted({*TICKER_TO_SECTOR.values(), "Unclassified"})
