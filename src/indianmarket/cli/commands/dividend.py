"""`imbot dividend` — high-yield Core+Satellite screener.

Replaces legacy/dividend_bot.py. Strategy in indianmarket.core.dividend.
"""

from __future__ import annotations

import typer

from .._render import banner, console, fx_line, info_panel, make_table
from ...core.dividend import score_dividend
from ...data import cache
from ...data.store import record_signal
from ...universe import DIVIDEND_CORE, DIVIDEND_SATELLITES


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    budget_inr: float = typer.Option(10_000.0, "--budget", "-b",
                                     help="Monthly SIP in INR"),
    top_n: int = typer.Option(4, "--top", help="Number of satellites to buy"),
    log_signals: bool = typer.Option(True, "--log/--no-log"),
) -> None:
    """Run the Core/Satellite dividend screener and print a buy list."""
    banner(
        "🇮🇳  DIVIDEND SNOWBALL SCREENER (v3.0)",
        "200-DMA momentum + PE/payout filters — no value traps.",
    )

    usd_inr, eur_inr = cache.cached_fx()
    fx_line(usd_inr, eur_inr)

    core_budget = budget_inr * 0.40
    sat_budget = budget_inr * 0.60

    portfolio_table = make_table(
        f"Core+Satellite Dividend Portfolio (₹{budget_inr:,.0f})",
        [
            ("Role", "magenta"), ("Ticker", "cyan"), ("Price", "green"),
            ("Yield", "bold red"), ("Qty", "white"),
            ("Cost (₹)", "bold green"), ("Cost (€)", "blue"),
        ],
    )

    total_spent = 0.0

    import math
    # --- Core: equal-weight ---
    per_core = core_budget / len(DIVIDEND_CORE)
    for tk in DIVIDEND_CORE:
        info = cache.cached_info(tk)
        hist = cache.cached_history(tk, period="1mo")
        if not info or hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        if math.isnan(price) or price <= 0:
            continue
        qty = int(per_core // price)
        if qty <= 0:
            continue
        cost = qty * price
        div_rate = info.get("dividendRate") or 0
        yield_pct = (div_rate / price * 100) if div_rate else 0.0
        portfolio_table.add_row(
            "[bold blue]CORE[/]", tk.replace(".NS", ""), f"₹{price:,.2f}",
            f"{yield_pct:.2f}%", str(qty),
            f"₹{cost:,.2f}", f"€{cost / eur_inr:,.2f}",
        )
        total_spent += cost
        if log_signals:
            record_signal(bot="dividend", action="BUY", ticker=tk, price=price,
                          score=yield_pct, qty_suggested=qty,
                          rationale="Dividend Core (equal-weight)")

    # --- Satellite: ranked by dividend score ---
    scored = []
    for tk in DIVIDEND_SATELLITES:
        info = cache.cached_info(tk)
        hist = cache.cached_history(tk, period="1mo")
        if not info or hist is None or hist.empty:
            continue
        price = float(hist["Close"].iloc[-1])
        if math.isnan(price) or price <= 0:
            continue
        s = score_dividend(info, price, ticker=tk)
        if s.passed:
            scored.append((s, price))

    scored.sort(key=lambda x: x[0].score, reverse=True)
    top = scored[:top_n]

    if top:
        per_sat = sat_budget / len(top)
        for s, price in top:
            if math.isnan(price) or price <= 0:
                continue
            qty = int(per_sat // price)
            if qty <= 0:
                continue
            cost = qty * price
            portfolio_table.add_row(
                "[bold magenta]SAT[/]", s.ticker.replace(".NS", ""),
                f"₹{price:,.2f}", f"{s.yield_pct:.2f}%", str(qty),
                f"₹{cost:,.2f}", f"€{cost / eur_inr:,.2f}",
            )
            total_spent += cost
            if log_signals:
                record_signal(
                    bot="dividend", action="BUY", ticker=s.ticker, price=price,
                    score=s.score, qty_suggested=qty,
                    rationale=f"Satellite (yield {s.yield_pct:.2f}%, score {s.score:.2f})",
                )

    console.print(portfolio_table)
    remaining = budget_inr - total_spent
    info_panel(
        f"[bold]Capital allocated:[/bold] ₹{total_spent:,.2f} (€{total_spent / eur_inr:,.2f})\n"
        f"[bold]Remaining cash reserve:[/bold] ₹{remaining:,.2f} (€{remaining / eur_inr:,.2f})\n"
        "Filters: 200-DMA, yield ∈ [3, 18]%, PE > 0, payout < 95%, beta-adjusted.",
        title="[bold gold1]Action Plan[/bold gold1]", border="green",
    )
