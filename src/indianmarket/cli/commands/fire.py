"""`imbot fire` — monthly F.I.R.E. allocation screener.

Replaces legacy/fire_builder_bot.py. Strategy core comes from
indianmarket.core.momentum + sizing; this file is presentation + I/O only.
"""

from __future__ import annotations

import datetime as dt

import typer
from rich.align import Align

from .._render import banner, console, fx_line, info_panel, make_table
from ...core.momentum import momentum_score, rank_alpha
from ...core.sizing import allocation_split
from ...data import cache, yahoo
from ...data.store import record_signal
from ...universe import ALPHA_CANDIDATES, NIFTY_INDEX, SAFE_CORE_ETFS


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    budget_eur: float = typer.Option(500.0, "--budget", "-b",
                                     help="Monthly SIP in Euros"),
    log_signals: bool = typer.Option(True, "--log/--no-log",
                                     help="Write signals to DuckDB"),
) -> None:
    """Monthly F.I.R.E. allocation: Core ETFs + top-3 momentum alpha."""
    banner(
        "🌍  F.I.R.E. WEALTH BUILDER (HYBRID STRATEGY)",
        "Cross-border monthly SIP. 40/60 Core/Alpha in bull, 80/20 in bear.",
    )

    usd_inr, eur_inr = cache.cached_fx()
    fx_line(usd_inr, eur_inr)
    budget_inr = budget_eur * eur_inr

    # Regime
    nifty = cache.cached_history(NIFTY_INDEX, period="1y")
    if nifty is None or nifty.empty:
        console.print("[bold red]Nifty data unavailable — defaulting to bull.[/bold red]")
        regime = "bull"
    else:
        from ...core.regime import nifty_regime
        regime = nifty_regime(nifty["Close"])

    regime_color = "green" if regime == "bull" else "red"
    console.print(Align.center(
        f"[bold]Market regime:[/bold] Nifty 50 is [bold {regime_color}]"
        f"{'BULL' if regime == 'bull' else 'BEAR'}[/bold {regime_color}] "
        f"({'risk-on' if regime == 'bull' else 'defensive'}).\n"
    ))

    alloc = allocation_split(budget_inr, regime)

    # --- Core bucket ---
    core_table = make_table("CORE — Index ETFs", [
        ("Ticker", "cyan"), ("Price", "green"), ("Qty", "white"),
        ("Cost (₹)", "bold green"), ("Cost (€)", "blue"),
    ])
    core_per_asset = alloc.core_inr / len(SAFE_CORE_ETFS)
    core_spent = 0.0
    import math
    for tk in SAFE_CORE_ETFS:
        hist = cache.cached_history(tk, period="1mo")
        if hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        if math.isnan(price) or price <= 0:
            continue
        qty = int(core_per_asset // price)
        cost = qty * price
        core_spent += cost
        core_table.add_row(
            tk.replace(".NS", ""), f"₹{price:,.2f}", str(qty),
            f"₹{cost:,.2f}", f"€{cost / eur_inr:,.2f}",
        )
        if qty > 0 and log_signals:
            record_signal(bot="fire", action="BUY", ticker=tk, price=price,
                          qty_suggested=qty, rationale="Core ETF (monthly SIP)")
    console.print(core_table)

    # --- Alpha bucket ---
    momentum_results = []
    for tk in ALPHA_CANDIDATES:
        hist = cache.cached_history(tk, period="1y")
        if hist is None or hist.empty:
            continue
        # Drop any NaN-priced rows that Yahoo sometimes returns
        hist = hist.dropna(subset=["Close"])
        if hist.empty:
            continue
        hist.name = tk
        momentum_results.append(momentum_score(hist))

    top = rank_alpha(momentum_results, top_n=3)
    alpha_table = make_table("ALPHA — Top Momentum", [
        ("Ticker", "cyan"), ("Price", "green"), ("6M %", "bold magenta"),
        ("Qty", "white"), ("Cost (₹)", "bold green"), ("Cost (€)", "blue"),
    ])
    alpha_spent = 0.0
    if top:
        per_alpha = alloc.alpha_inr / len(top)
        for r in top:
            if math.isnan(r.price) or r.price <= 0:
                continue
            qty = int(per_alpha // r.price)
            cost = qty * r.price
            alpha_spent += cost
            alpha_table.add_row(
                r.ticker.replace(".NS", ""), f"₹{r.price:,.2f}",
                f"{r.score:+.1f}%", str(qty),
                f"₹{cost:,.2f}", f"€{cost / eur_inr:,.2f}",
            )
            if qty > 0 and log_signals:
                record_signal(
                    bot="fire", action="BUY", ticker=r.ticker, price=r.price,
                    score=r.score, qty_suggested=qty,
                    rationale=f"Top-3 alpha (6M momentum {r.score:+.1f}%)",
                )
    console.print(alpha_table)

    total_spent = core_spent + alpha_spent
    remaining = budget_inr - total_spent
    info_panel(
        f"[bold]Total allocated:[/bold] ₹{total_spent:,.2f} (€{total_spent / eur_inr:,.2f})\n"
        f"[bold]Remaining cash reserve:[/bold] ₹{remaining:,.2f} (€{remaining / eur_inr:,.2f})\n"
        f"[bold]Regime tilt:[/bold] {alloc.core_pct * 100:.0f}% Core / "
        f"{alloc.alpha_pct * 100:.0f}% Alpha — "
        f"{dt.datetime.now().strftime('%B %Y')}.\n",
        title=f"[bold gold1]Monthly Execution Plan ({dt.datetime.now().strftime('%b %Y')})[/bold gold1]",
        border="green",
    )
