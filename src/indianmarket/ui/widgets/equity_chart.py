"""Equity curve chart.

Uses `textual-plotext` for a real terminal chart; falls back to an ASCII
sparkline (core.indicators.sparkline) on import or render failure — handy
when running over a flaky SSH session or on a constrained Pi.
"""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import Vertical

from ..data_provider import get_equity_curve
from ...core.indicators import sparkline


try:
    from textual_plotext import PlotextPlot
    HAS_PLOTEXT = True
except Exception:                                              # pragma: no cover
    HAS_PLOTEXT = False


class EquityChart(Vertical):
    """Title + chart (plotext if available, sparkline fallback). Refresh 5s."""

    DEFAULT_CSS = """
    EquityChart { height: 1fr; border: round $accent; padding: 0 1; }
    EquityChart #title { content-align: center middle; color: $accent; }
    EquityChart #plot  { height: 1fr; }
    EquityChart #spark { padding: 1; content-align: center middle; }
    """

    def compose(self):
        yield Static("[bold]Equity Curve[/bold] [dim](last 90 ticks)[/dim]", id="title")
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
        except Exception as e:
            (self.query_one("#plot" if HAS_PLOTEXT else "#spark", Static)
             ).update(f"[red]chart error: {e}[/red]")
            return

        if not curve:
            target = self.query_one("#spark" if not HAS_PLOTEXT else None, Static) \
                     if not HAS_PLOTEXT else None
            if target:
                target.update("[dim]No equity history yet — daemon will populate this.[/dim]")
            return

        values = [v for _, v in curve]

        if HAS_PLOTEXT:
            plot = self.query_one("#plot", PlotextPlot)
            p = plot.plt
            p.clear_data()
            p.plot(values, marker="braille")
            p.title("")
            p.theme("dark")
            plot.refresh()
        else:
            self.query_one("#spark", Static).update(
                f"{sparkline(values, width=60)}   "
                f"₹{values[0]:,.0f} → ₹{values[-1]:,.0f}"
            )
