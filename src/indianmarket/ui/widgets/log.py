"""Events log — daemon + paper_trader INFO/WARN/ERROR rows."""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import VerticalScroll

from ..data_provider import get_recent_events


class EventsPanel(VerticalScroll):
    DEFAULT_CSS = """
    EventsPanel { height: 1fr; border: round $accent; padding: 0 1; }
    EventsPanel #title { content-align: center middle; color: $accent; }
    EventsPanel #body  { padding: 0 1; }
    """

    def compose(self):
        yield Static("[bold]Events / Log[/bold]", id="title")
        yield Static("", id="body")

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(5.0, self.refresh_data)

    def refresh_data(self) -> None:
        body = self.query_one("#body", Static)
        try:
            events = get_recent_events(limit=15)
        except Exception as e:
            body.update(f"[red]log error: {e}[/red]")
            return
        if not events:
            body.update("[dim]No events yet — start the daemon to see activity.[/dim]")
            return
        lines = []
        for e in events:
            ts_str = e.ts.strftime("%H:%M:%S") if hasattr(e.ts, "strftime") else str(e.ts)
            color = {"WARN": "yellow", "ERROR": "red",
                     "INFO": "green"}.get(e.level, "white")
            lines.append(f"[dim]{ts_str}[/dim]  [{color}]{e.level:<5}[/{color}]  "
                         f"[cyan]{e.source}[/cyan]  {e.message}")
        body.update("\n".join(lines))
