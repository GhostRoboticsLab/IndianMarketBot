"""`imbot project` — cross-border F.I.R.E. projector.

Replaces legacy/project.py. Strategy in indianmarket.core.projection.
"""

from __future__ import annotations

import typer

from .._render import banner, console, fx_line, info_panel, make_table
from ...core.projection import project_fire
from ...data import cache


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    years: int = typer.Option(15, "--years", "-y", help="Projection horizon"),
    sip_eur: float = typer.Option(500.0, "--sip", help="Monthly SIP in €"),
    expense_eur: float = typer.Option(2500.0, "--expense",
                                      help="Today's monthly target expense in €"),
    swr: float = typer.Option(3.5, "--swr", help="Safe Withdrawal Rate %"),
    inr_return: float = typer.Option(16.0, "--inr-return"),
    inr_drift: float = typer.Option(3.0, "--inr-drift",
                                    help="Annual INR depreciation vs EUR %"),
    eu_inflation: float = typer.Option(2.5, "--eu-inflation"),
) -> None:
    """Forward F.I.R.E. projection with cross-border math."""
    banner(
        "🌍  CROSS-BORDER F.I.R.E. PROJECTOR  (EU → INDIA)",
        f"€{sip_eur:,.0f}/mo for {years}y at {inr_return:.1f}% INR return "
        f"net of {inr_drift:.1f}% INR drift.",
    )

    usd_inr, eur_inr = cache.cached_fx()
    fx_line(usd_inr, eur_inr)

    result = project_fire(
        years=years, monthly_sip_eur=sip_eur, target_expense_eur=expense_eur,
        swr_pct=swr, inr_return_pct=inr_return,
        inr_depreciation_pct=inr_drift, eu_inflation_pct=eu_inflation,
    )

    table = make_table(
        f"{years}-Year EUR-FIRE Projection",
        [
            ("Year", "white"), ("Invested €", "magenta"),
            ("Portfolio €", "bold green"), ("Real € (today)", "yellow"),
            (f"SWR @ {swr}%", "bold bright_green"),
            ("Inflated expense €", "bold red"), ("F.I.R.E.", "magenta"),
        ],
    )
    for s in result.snapshots:
        table.add_row(
            str(s.year), f"€{s.invested:,.0f}", f"€{s.nominal_value:,.0f}",
            f"€{s.real_value:,.0f}", f"€{s.safe_withdrawal:,.0f}",
            f"€{s.inflated_expense:,.0f}",
            "🔥 YES" if s.fire_achieved else "—",
        )
    console.print(table)

    if result.fire_month:
        y, m = divmod(result.fire_month, 12)
        msg = (f"[bold green]🔥 FIRE crossover at year {y}, month {m}![/]\n"
               f"Safe monthly withdrawal first covers your inflated expenses there.")
    else:
        last = result.snapshots[-1] if result.snapshots else None
        if last:
            pct = (last.safe_withdrawal / last.inflated_expense) * 100
            msg = (f"[bold red]⏳ FIRE not yet achieved by year {years}.[/]\n"
                   f"By the final year your SWR income covers "
                   f"{pct:.1f}% of inflated expenses.")
        else:
            msg = "[bold red]No projection data — check inputs.[/]"

    info_panel(
        f"{msg}\n\n"
        f"[bold]Effective EUR return:[/bold] "
        f"{result.effective_eur_return * 100:.2f}%/year "
        f"(after {inr_drift:.1f}% INR drift)",
        title="[bold gold1]Geo-arbitrage verdict[/bold gold1]", border="gold1",
    )
