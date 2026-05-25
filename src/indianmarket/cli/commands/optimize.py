"""`imbot optimize` — grid-search the swing strategy on real data."""

from __future__ import annotations

import pandas as pd
import typer
from rich.progress import track

from .._render import banner, console, info_panel, make_table
from ...core.models import SwingBacktestConfig
from ...data import yahoo
from ...optimize.grid_search import SWEEPABLE, parse_range, run_grid
from ...universe import FNO_UNIVERSE, NIFTY_INDEX


app = typer.Typer(no_args_is_help=False, add_completion=False)


def _download(tickers: list[str], years: int) -> dict[str, pd.DataFrame]:
    end = pd.Timestamp.now()
    start = end - pd.DateOffset(years=years + 1)
    out: dict[str, pd.DataFrame] = {}
    for t in track(tickers, description="Downloading..."):
        df = yahoo.fetch_history_sync(t, start=start.strftime("%Y-%m-%d"),
                                      end=end.strftime("%Y-%m-%d"))
        if df is not None and not df.empty:
            out[t] = df
    return out


@app.callback(invoke_without_command=True)
def main(
    years: int = typer.Option(2, "--years", "-y"),
    capital: float = typer.Option(1_000_000.0, "--capital"),
    param: list[str] = typer.Option(
        None, "--param", "-p",
        help="Sweep 'name=range'. Example: --param atr-mult=2.0,3.0,0.25",
    ),
    list_params: bool = typer.Option(False, "--list",
                                     help="List the sweepable parameter names"),
) -> None:
    """Run a grid search over swing backtest parameters.

    Example:
        imbot optimize --param atr-mult=2.0,3.0,0.25 --param time-stop=15,30,5
    """
    if list_params:
        for name, field in SWEEPABLE.items():
            console.print(f"  [cyan]{name:<14}[/cyan] -> {field}")
        return

    banner("🔬  SWING STRATEGY GRID SEARCH", f"{years}y window · ₹{capital:,.0f} cap")

    if not param:
        console.print(
            "[bold red]No --param specified.[/] Try `imbot optimize --list`."
        )
        raise typer.Exit(code=1)

    sweeps: dict[str, list[float]] = {}
    for p in param:
        if "=" not in p:
            raise typer.BadParameter(f"--param expects name=range, got {p!r}")
        name, spec = p.split("=", 1)
        sweeps[name.strip()] = parse_range(spec)

    tickers = list(FNO_UNIVERSE) + [NIFTY_INDEX]
    prices = _download(tickers, years)
    if NIFTY_INDEX not in prices:
        console.print("[bold red]Failed to fetch Nifty — abort.[/]")
        raise typer.Exit(code=1)
    nifty = prices.pop(NIFTY_INDEX)

    base = SwingBacktestConfig(years=years, initial_capital=capital)
    results = run_grid(prices, nifty, list(FNO_UNIVERSE),
                       base_cfg=base, sweeps=sweeps)

    table = make_table(
        f"Grid search ({len(results)} runs)",
        [(n, "cyan") for n in sweeps] + [
            ("ROI %", "bold green"), ("Trades", "white"),
            ("Win %", "yellow"), ("Max DD %", "bold red"),
        ],
    )
    for params, res in sorted(results, key=lambda r: r[1].roi_pct, reverse=True):
        row = [str(params[n]) for n in sweeps]
        total = res.wins + res.losses
        win = (res.wins / total * 100) if total else 0.0
        row += [
            f"[bold {'green' if res.roi_pct >= 0 else 'red'}]{res.roi_pct:.2f}%[/]",
            str(total), f"{win:.1f}%", f"-{res.max_drawdown_pct:.2f}%",
        ]
        table.add_row(*row)
    console.print(table)

    best_params, best_res = max(results, key=lambda r: r[1].roi_pct)
    info_panel(
        f"Best run: [bold green]{best_res.roi_pct:.2f}% ROI[/] with "
        f"params {best_params}. Win rate "
        f"{(best_res.wins / max(best_res.wins + best_res.losses, 1) * 100):.1f}%, "
        f"max DD -{best_res.max_drawdown_pct:.2f}%.",
        title="[bold gold1]Optimum[/bold gold1]", border="gold1",
    )
