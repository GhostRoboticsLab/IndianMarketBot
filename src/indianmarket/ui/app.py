"""Textual app for the imbot dashboard.

Layout (terminal 120×40):

┌── HEADER ────────────────────────────────────────────────────────┐
│ Equity chart           │ Live positions                          │
├────────────────────────┼─────────────────────────────────────────┤
│ Bot Brain              │ Signals Today                           │
├────────────────────────┼─────────────────────────────────────────┤
│ Events / Log           │ (spans full width on small terminals)   │
├──────────────────────── STATUS BAR ──────────────────────────────┤
└── footer: [q] quit  [r] refresh ─────────────────────────────────┘

Each widget polls DuckDB on its own timer (1-10s); reads never block writers.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid
from textual.widgets import Footer

from .widgets.account import StatusBar
from .widgets.brain import BrainPanel
from .widgets.equity_chart import EquityChart
from .widgets.header import HeaderBar
from .widgets.log import EventsPanel
from .widgets.positions import PositionsPanel
from .widgets.signals import SignalsPanel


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
        with Grid(id="main"):
            yield EquityChart()
            yield PositionsPanel()
            yield BrainPanel()
            yield SignalsPanel()
            yield EventsPanel()
            # 6th cell intentionally left empty (could host extra widgets later)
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
