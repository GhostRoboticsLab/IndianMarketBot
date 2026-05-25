"""`imbot swing` — EOD swing-setup scanner.

Replaces legacy/swing_trade_bot.py. Strategy in indianmarket.core.swing.
"""

from __future__ import annotations

import typer
from rich.progress import track

from .._render import banner, console, info_panel, make_table
from ...core.regime import nifty_regime
from ...core.swing import swing_setup
from ...data import cache
from ...data.store import record_signal
from ...universe import FNO_UNIVERSE, NIFTY_INDEX


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    top_n: int = typer.Option(5, "--top", help="Show top N setups"),
    rr_target: float = typer.Option(2.5, "--rr", help="Hard target multiple of R"),
    universe: str = typer.Option("fno", "--universe", "-u",
                                 help="Universe key: 'fno' (default, ~90 stocks)"),
    log_signals: bool = typer.Option(True, "--log/--no-log"),
) -> None:
    """Scan the universe for V4.0 swing setups (MACD + RSI + 20-DMA + vol)."""
    banner(
        "⚡  INTRA-WEEK SWING TRADER  (V4.0)",
        "ATR stop, RS filter, MACD + RSI + 20-DMA + volume confirmation.",
    )

    universe_list = FNO_UNIVERSE if universe == "fno" else FNO_UNIVERSE

    nifty = cache.cached_history(NIFTY_INDEX, period="6mo")
    nifty_close = nifty["Close"] if nifty is not None and not nifty.empty else None
    if nifty_close is not None:
        regime = nifty_regime(nifty_close, dma_window=20)
        if regime == "bear":
            console.print(
                "[bold red]Market regime alert:[/] Nifty 50 below its 20-DMA — "
                "cash is a position. Setups still shown but use caution.\n",
            )

    setups = []
    for tk in track(universe_list, description="Scanning universe..."):
        hist = cache.cached_history(tk, period="1y")
        if hist is None or hist.empty:
            continue
        hist.name = tk
        setup = swing_setup(hist, nifty_close=nifty_close, rr_target=rr_target)
        if setup is not None:
            setups.append(setup)

    if not setups:
        info_panel(
            "[bold red]No V4.0 setups passed all filters today.[/bold red]\n"
            "Cash is a position. Don't force trades.",
            title="[bold red]No-trade Day[/bold red]", border="red",
        )
        return

    setups.sort(key=lambda s: s.score, reverse=True)
    top = setups[:top_n]

    table = make_table(
        f"Top {len(top)} Swing Setups (Buy EOD, ~15-day hold)",
        [
            ("Ticker", "cyan"), ("Price", "green"), ("Stop", "bold red"),
            ("Target", "bold green"), ("Score", "magenta"),
            ("ATR risk %", "yellow"), ("Triggers", None),
        ],
    )
    for s in top:
        risk_pct = (s.risk_per_share / s.price) * 100
        target_str = f"₹{s.target:,.2f}" if s.target else "—"
        table.add_row(
            s.ticker.replace(".NS", ""), f"₹{s.price:,.2f}",
            f"₹{s.stop_loss:,.2f}", target_str, str(s.score),
            f"{risk_pct:.2f}%", ", ".join(s.triggers),
        )
        if log_signals:
            record_signal(
                bot="swing", action="BUY", ticker=s.ticker, price=s.price,
                score=s.score, stop_loss=s.stop_loss, target=s.target,
                rationale=", ".join(s.triggers),
                payload={"atr": s.atr, "risk_per_share": s.risk_per_share},
            )
    console.print(table)

    info_panel(
        "1. EOD execution only (3:15–3:25 PM IST) to avoid indicator repainting.\n"
        "2. Place a GTT stop-loss order immediately after entry.\n"
        "3. Risk per trade is set by your sizing: 1% of equity divided by ATR risk.\n"
        f"4. Time stop: close any position at {20} trading days regardless of P&L.",
        title="[bold red]Discipline[/bold red]", border="red",
    )
