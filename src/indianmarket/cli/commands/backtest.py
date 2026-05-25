"""`imbot backtest` — run dividend SIP or swing V4.0 backtests."""

from __future__ import annotations

import pandas as pd
import typer
from rich.progress import track

from .._render import banner, console, info_panel, make_table
from ...core.backtest import run_dividend_backtest, run_swing_backtest
from ...core.models import DividendBacktestConfig, SwingBacktestConfig
from ...data import cache, yahoo
from ...universe import (
    ALPHA_CANDIDATES, EUR_INR, NIFTY_INDEX, SAFE_CORE_ETFS,
)


app = typer.Typer(no_args_is_help=True, add_completion=False)


def _download_universe(tickers: list[str], years: int) -> dict[str, pd.DataFrame]:
    """Fetch OHLCV+dividends for each ticker, with a 1-year buffer."""
    end = pd.Timestamp.now()
    start = end - pd.DateOffset(years=years + 1)
    out: dict[str, pd.DataFrame] = {}
    for t in track(tickers, description="Downloading history..."):
        df = yahoo.fetch_history_sync(
            t, start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"),
        )
        if df is not None and not df.empty:
            out[t] = df
    return out


@app.command()
def dividend(
    years: int = typer.Option(5, "--years", "-y"),
    sip_eur: float = typer.Option(500.0, "--sip"),
    eu_inflation: float = typer.Option(2.5, "--eu-inflation"),
) -> None:
    """Run the dividend-snowball backtest (Route 1) on live Yahoo data."""
    banner(
        "🌍  GEO-ARBITRAGE DIVIDEND BACKTEST (Route 1)",
        f"€{sip_eur:,.0f}/mo SIP, {years}y window, "
        f"FX-converted EUR→INR on each SIP day, DRIP reinvestment.",
    )

    tickers = list(SAFE_CORE_ETFS) + list(ALPHA_CANDIDATES) + [NIFTY_INDEX, EUR_INR]
    prices = _download_universe(tickers, years)

    if NIFTY_INDEX not in prices:
        console.print("[bold red]Failed to fetch Nifty 50 — cannot run backtest.[/]")
        raise typer.Exit(code=1)

    nifty = prices.pop(NIFTY_INDEX)
    eur_inr = prices.pop(EUR_INR)["Close"] if EUR_INR in prices else pd.Series(
        [90.0] * len(nifty), index=nifty.index,
    )

    cfg = DividendBacktestConfig(
        years=years, monthly_sip_eur=sip_eur, eu_inflation_pct=eu_inflation,
    )
    result = run_dividend_backtest(
        prices=prices, nifty=nifty, eur_inr=eur_inr,
        core_tickers=list(SAFE_CORE_ETFS), alpha_tickers=list(ALPHA_CANDIDATES),
        cfg=cfg,
    )

    _, eur_inr_now = cache.cached_fx()
    table = make_table(
        f"{years}-Year Geo-Arbitrage Backtest (€{sip_eur:,.0f}/mo SIP)",
        [("Metric", "bold cyan"), ("Value", "white")],
    )
    table.add_row("Total invested (€)", f"€{result.total_invested:,.2f}")
    table.add_row("Final portfolio value (€)",
                  f"[bold green]€{result.final_equity:,.2f}[/]")
    table.add_row("Net profit (€)",
                  f"[bold {'green' if result.net_profit >= 0 else 'red'}]"
                  f"€{result.net_profit:,.2f}[/]")
    table.add_row("Absolute ROI", f"{result.roi_pct:.2f}%")
    if result.xirr_pct is not None:
        # Inflation-adjusted real return
        real = ((1 + result.xirr_pct / 100) / (1 + eu_inflation / 100) - 1) * 100
        table.add_row("Annualized XIRR (nominal)", f"{result.xirr_pct:.2f}%")
        table.add_row(f"Real XIRR (after {eu_inflation}% inflation)",
                      f"{real:.2f}%")
    console.print(table)

    info_panel(
        "Strategy: bull-market 40/60 Core/Alpha tilt, bear-market 80/20. "
        "200-DMA filter + 52W high check on alpha picks. Dividends reinvested "
        "(DRIP) on ex-dates.",
        title="[bold gold1]Backtest notes[/bold gold1]", border="gold1",
    )


@app.command()
def swing(
    years: int = typer.Option(2, "--years", "-y"),
    capital: float = typer.Option(1_000_000.0, "--capital", "-c",
                                  help="Starting capital in INR"),
    walk_forward: int = typer.Option(
        0, "--walk-forward", "-w",
        help="Run N non-overlapping windows for out-of-sample evaluation",
    ),
) -> None:
    """Run the swing V4.0 backtest (Route 3 / paper trader logic)."""
    banner(
        "⚡  SWING V4.0 BACKTEST (Route 3)",
        f"₹{capital:,.0f} starting capital · ATR 1%-risk sizing · "
        f"RS + breadth gating · trailing stop + time stop.",
    )

    from ...universe import FNO_UNIVERSE
    tickers = list(FNO_UNIVERSE) + [NIFTY_INDEX]
    prices = _download_universe(tickers, years)
    if NIFTY_INDEX not in prices:
        console.print("[bold red]Failed to fetch Nifty 50 — cannot run backtest.[/]")
        raise typer.Exit(code=1)
    nifty = prices.pop(NIFTY_INDEX)

    cfg = SwingBacktestConfig(years=years, initial_capital=capital)

    # Walk-forward mode: run N non-overlapping windows + aggregate
    if walk_forward > 1:
        from ...core.backtest import run_walkforward_swing
        windows = run_walkforward_swing(
            prices, nifty, list(FNO_UNIVERSE), cfg, n_windows=walk_forward,
        )
        wf_table = make_table(
            f"Walk-forward swing ({walk_forward} windows)",
            [("Window", "cyan"), ("Period", "dim"), ("ROI %", "bold green"),
             ("Trades", "white"), ("Win %", "yellow"), ("Max DD %", "bold red")],
        )
        positive_windows = 0
        rois = []
        for i, (start, end, r) in enumerate(windows, 1):
            total = r.wins + r.losses
            win_rate = (r.wins / total * 100) if total else 0.0
            rois.append(r.roi_pct)
            if r.roi_pct > 0: positive_windows += 1
            wf_table.add_row(
                f"#{i}", f"{start.strftime('%Y-%m')} → {end.strftime('%Y-%m')}",
                f"[bold {'green' if r.roi_pct >= 0 else 'red'}]{r.roi_pct:.2f}%[/]",
                str(total), f"{win_rate:.1f}%", f"-{r.max_drawdown_pct:.2f}%",
            )
        console.print(wf_table)
        mean_roi = sum(rois) / len(rois) if rois else 0.0
        worst = min(rois) if rois else 0.0
        info_panel(
            f"Mean ROI across windows: [bold]{mean_roi:.2f}%[/]\n"
            f"Worst window: [bold red]{worst:.2f}%[/]\n"
            f"Positive windows: [bold]{positive_windows}/{len(windows)}[/]\n\n"
            "A strategy that is positive in 4-of-5 windows is far more "
            "trustworthy than one that only works on a single lucky run.",
            title="[bold gold1]Out-of-sample summary[/bold gold1]", border="gold1",
        )
        return

    result = run_swing_backtest(
        prices=prices, nifty=nifty, universe=list(FNO_UNIVERSE), cfg=cfg,
    )

    table = make_table(
        f"{years}-Year Swing V4.0 Results",
        [("Metric", "bold cyan"), ("Value", "white")],
    )
    table.add_row("Starting capital", f"₹{result.total_invested:,.2f}")
    table.add_row("Final capital",
                  f"[bold {'green' if result.final_equity >= result.total_invested else 'red'}]"
                  f"₹{result.final_equity:,.2f}[/]")
    table.add_row("Net profit", f"₹{result.net_profit:,.2f}")
    table.add_row("ROI", f"{result.roi_pct:.2f}%")
    table.add_row("Max drawdown",
                  f"[bold {'red' if result.max_drawdown_pct > 15 else 'yellow'}]"
                  f"-{result.max_drawdown_pct:.2f}%[/]")
    total = result.wins + result.losses
    win_rate = (result.wins / total * 100) if total else 0.0
    table.add_row("Trades", str(total))
    table.add_row("Wins / Losses",
                  f"[green]{result.wins}[/] / [red]{result.losses}[/]")
    table.add_row("Win rate",
                  f"[bold {'green' if win_rate >= 40 else 'yellow'}]"
                  f"{win_rate:.1f}%[/]")
    if result.trades:
        avg_win = sum(t.pnl_pct for t in result.trades if t.net_pnl > 0) / max(result.wins, 1)
        avg_loss = sum(t.pnl_pct for t in result.trades if t.net_pnl <= 0) / max(result.losses, 1)
        table.add_row("Avg winner / loser",
                      f"[green]+{avg_win:.2f}%[/] / [red]{avg_loss:.2f}%[/]")
        if avg_loss != 0:
            table.add_row("Risk/reward ratio", f"{abs(avg_win / avg_loss):.2f} : 1")
    console.print(table)

    info_panel(
        "ATR-based 1%-risk sizing · RS filter (must outperform Nifty) · "
        "market-breadth gate (>40% of universe above 50-DMA) · Chandelier "
        "trailing stop (close - 2.5×ATR) · hard time stop fires on winners too.",
        title="[bold cyan]V4.0 features[/bold cyan]", border="cyan",
    )

    if result.trades:
        last_trades = make_table("Last 5 trades",
            [("Exit", "dim"), ("Ticker", "cyan"), ("Days", "white"),
             ("Reason", None), ("PnL %", None)])
        for tr in result.trades[-5:]:
            color = "green" if tr.pnl_pct > 0 else "red"
            last_trades.add_row(
                tr.exit_ts.strftime("%Y-%m-%d"),
                tr.ticker.replace(".NS", ""),
                str((tr.exit_ts - tr.entry_ts).days),
                tr.reason, f"[{color}]{tr.pnl_pct:+.2f}%[/]",
            )
        console.print(last_trades)
