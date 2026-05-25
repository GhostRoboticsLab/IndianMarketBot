"""Textual app for the imbot dashboard.

Layout (terminal 120×40):

┌── HeaderBar (equity, cash, FX, LIVE/CLOSED) ─────────────────────┐
│── TickerBar (Nifty · BankNifty · EURINR · USDINR · VIX) ─────────│
├──────────────────────────┬───────────────────────────────────────┤
│ Equity + drawdown chart  │ Live positions (with sparkline col)   │
├──────────────────────────┼───────────────────────────────────────┤
│ Allocation (stacked bar) │ Signals Today                         │
├──────────────────────────┼───────────────────────────────────────┤
│ Bot Brain                │ Events / Log                          │
├──────────── StatusBar (regime · breadth · NSE) ──────────────────┤
└── footer: [q] quit  [r] refresh  [d] theme ─────────────────────┘

Each widget polls DuckDB on its own timer (1-5s); reads never block writers.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid
from textual.widgets import Footer

from .widgets.account import StatusBar
from .widgets.allocation import AllocationPanel
from .widgets.brain import BrainPanel
from .widgets.equity_chart import EquityChart
from .widgets.header import HeaderBar
from .widgets.log import EventsPanel
from .widgets.positions import PositionsPanel
from .widgets.signals import SignalsPanel
from .widgets.ticker_bar import TickerBar


class IndianMarketApp(App):
    """The imbot live dashboard."""

    CSS = """
    Screen {
        background: $surface-darken-1;
    }
    #main {
        grid-size: 2 3;
        grid-rows: 1fr 1fr 1fr;
        grid-columns: 1fr 1fr;
        grid-gutter: 1;
        padding: 1;
    }
    """

    TITLE = "IndianMarketBot — Live Dashboard"
    SUB_TITLE = "Strategy core · Daemon · Textual"

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("r", "refresh_all", "Refresh"),
        Binding("d", "toggle_dark", "Theme"),
    ]

    def compose(self) -> ComposeResult:
        yield HeaderBar()
        yield TickerBar()
        with Grid(id="main"):
            yield EquityChart()
            yield PositionsPanel()
            yield AllocationPanel()
            yield SignalsPanel()
            yield BrainPanel()
            yield EventsPanel()
        yield StatusBar()
        yield Footer()

    def action_refresh_all(self) -> None:
        """Manually re-run every panel's refresh_data."""
        for w in self.walk_children():
            if hasattr(w, "refresh_data"):
                try:
                    w.refresh_data()
                except Exception:                  # pragma: no cover
                    pass


def run_app() -> None:
    IndianMarketApp().run()


if __name__ == "__main__":
    run_app()
