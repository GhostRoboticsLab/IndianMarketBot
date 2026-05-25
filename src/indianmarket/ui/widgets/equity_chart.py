"""Equity curve chart with drawdown overlay + trade markers.

Uses textual-plotext when available; falls back to an ASCII sparkline plus
a textual drawdown line + recent-trades summary.
"""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import Vertical

from ..data_provider import (
    get_drawdown_series, get_equity_curve, get_trade_markers,
)
from ...core.indicators import sparkline


try:
    from textual_plotext import PlotextPlot
    HAS_PLOTEXT = True
except Exception:                                              # pragma: no cover
    HAS_PLOTEXT = False


class EquityChart(Vertical):
    """Equity + drawdown line + recent trade markers. Refresh every 5s."""

    DEFAULT_CSS = """
    EquityChart { height: 1fr; border: round $accent; padding: 0 1; }
    EquityChart #title { content-align: center middle; color: $accent; }
    EquityChart #plot  { height: 1fr; }
    EquityChart #spark { padding: 1; }
    """

    def compose(self):
        yield Static(
            "[bold]Equity Curve[/bold] [dim](90 ticks · drawdown overlay)[/dim]",
            id="title",
        )
        if HAS_PLOTEXT:
            yield PlotextPlot(id="plot")
        else:
            yield Static("", id="spark")

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(5.0, self.refresh_data)

    def refresh_data(self) -> None:
        try:
            curve = get_equity_curve(limit=90)
            dd = get_drawdown_series(limit=90)
            markers = get_trade_markers(limit=50)
        except Exception as e:
            self._render_empty(f"[red]chart error: {e}[/red]")
            return

        if not curve:
            self._render_empty("[dim]No equity history yet — start the daemon.[/dim]")
            return

        if HAS_PLOTEXT:
            plot = self.query_one("#plot", PlotextPlot)
            p = plot.plt
            p.clear_data()
            p.clear_figure()
            p.theme("dark")

            equity_values = [v for _, v in curve]
            p.plot(equity_values, marker="braille", color="green")
            p.ylabel("Equity (₹)")

            # Overlay trade markers — scatter on the same axis, mapped to
            # nearest equity index by timestamp.
            win_x, win_y, loss_x, loss_y = [], [], [], []
            for exit_ts, _ticker, pnl_pct in markers:
                idx = _nearest_idx(curve, exit_ts)
                if idx is None:
                    continue
                if pnl_pct >= 0:
                    win_x.append(idx); win_y.append(equity_values[idx])
                else:
                    loss_x.append(idx); loss_y.append(equity_values[idx])
            if win_x:
                p.scatter(win_x, win_y, marker="▲", color="bright_green")
            if loss_x:
                p.scatter(loss_x, loss_y, marker="▼", color="red")

            plot.refresh()
        else:
            # Fallback: 2-line sparkline (equity above, drawdown % below)
            values = [v for _, v in curve]
            dd_values = [d for _, _, d in dd]
            wins = sum(1 for _, _, p in markers if p > 0)
            losses = len(markers) - wins
            self.query_one("#spark", Static).update(
                f"Equity: {sparkline(values, width=60)}  "
                f"₹{values[0]:,.0f} → ₹{values[-1]:,.0f}\n"
                f"DD:     {sparkline(dd_values, width=60)}  "
                f"max {min(dd_values, default=0):.2f}%\n"
                f"Trades: [green]▲{wins}[/green] [red]▼{losses}[/red]"
            )

    def _render_empty(self, message: str) -> None:
        """Best-effort 'no data' state. PlotextPlot doesn't take text; we
        clear it and update the title widget instead."""
        if HAS_PLOTEXT:
            plot = self.query_one("#plot", PlotextPlot)
            plot.plt.clear_data()
            plot.plt.clear_figure()
            plot.refresh()
        else:
            self.query_one("#spark", Static).update(message)
        # Always reflect the message in the title so the user sees it.
        self.query_one("#title", Static).update(
            f"[bold]Equity Curve[/bold]  ·  {message}"
        )


def _nearest_idx(curve: list[tuple], target_ts) -> int | None:
    """Return the index of the equity_history row whose ts is closest to target."""
    if not curve:
        return None
    closest, best = 0, None
    for i, (ts, _) in enumerate(curve):
        delta = abs((ts - target_ts).total_seconds()) if hasattr(ts, "__sub__") else 0
        if best is None or delta < best:
            best, closest = delta, i
    return closest
