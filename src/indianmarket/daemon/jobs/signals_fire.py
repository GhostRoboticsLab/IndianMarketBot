"""Monthly (last NSE day, 16:30 IST): regenerate F.I.R.E. allocation.

Same logic as `imbot fire` but emits structured BUY signals instead of
printing a Rich table.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from ...config import load_config
from ...core.momentum import momentum_score, rank_alpha
from ...core.regime import nifty_regime
from ...core.sizing import allocation_split
from ...data import yahoo
from ...data.store import record_signal, with_async_connection
from ...universe import ALPHA_CANDIDATES, NIFTY_INDEX, SAFE_CORE_ETFS


log = logging.getLogger("indianmarket.jobs.fire")


async def regenerate_fire_allocation() -> None:
    cfg = load_config()
    sip_eur = cfg["sip"]["amount_eur"]
    usd_inr, eur_inr = await yahoo.fetch_fx_rates_async(
        fallback_usd_inr=cfg["fx"]["usd_inr_fallback"],
        fallback_eur_inr=cfg["fx"]["eur_inr_fallback"],
    )
    budget_inr = sip_eur * eur_inr

    nifty = await yahoo.fetch_history_async(NIFTY_INDEX, period="1y")
    regime = nifty_regime(nifty["Close"]) if nifty is not None and not nifty.empty else "bull"
    alloc = allocation_split(budget_inr, regime)

    # Core: equal-weight ETFs
    for tk in SAFE_CORE_ETFS:
        hist = await yahoo.fetch_history_async(tk, period="1mo")
        if hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        per_core = alloc.core_inr / len(SAFE_CORE_ETFS)
        qty = int(per_core // price)
        if qty <= 0:
            continue
        record_signal(
            bot="fire", action="BUY", ticker=tk, price=price,
            qty_suggested=qty, rationale=f"Core ETF (monthly SIP @{regime})",
        )

    # Alpha: top-3 by momentum
    momentum_results = []
    for tk in ALPHA_CANDIDATES:
        hist = await yahoo.fetch_history_async(tk, period="1y")
        if hist is None or hist.empty:
            continue
        hist.name = tk
        momentum_results.append(momentum_score(hist))
    top = rank_alpha(momentum_results, top_n=3)

    if top:
        per_alpha = alloc.alpha_inr / len(top)
        for r in top:
            qty = int(per_alpha // r.price)
            if qty <= 0:
                continue
            record_signal(
                bot="fire", action="BUY", ticker=r.ticker, price=r.price,
                score=r.score, qty_suggested=qty,
                rationale=f"Top-3 alpha (6M momentum {r.score:+.1f}%) @{regime}",
            )

    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "signals_fire",
             f"FIRE allocation regenerated ({regime}, "
             f"core ₹{alloc.core_inr:,.0f}, alpha ₹{alloc.alpha_inr:,.0f})",
             "{}"),
        )
    log.info("signals_fire: %s tilt, top %d alpha", regime, len(top))
