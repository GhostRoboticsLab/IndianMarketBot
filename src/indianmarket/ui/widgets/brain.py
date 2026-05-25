"""Bot Brain — recent THOUGHT-level events (what the bot is reasoning about)."""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import VerticalScroll

from ..data_provider import get_bot_thoughts, get_recent_events


class BrainPanel(VerticalScroll):
    DEFAULT_CSS = """
    BrainPanel { height: 1fr; border: round $accent; padding: 0 1; }
    BrainPanel #title { content-align: center middle; color: $accent; }
    BrainPanel #body  { padding: 0 1; }
    """

    def compose(self):
        yield Static("[bold]Bot Brain[/bold] [dim](last 10 thoughts)[/dim]", id="title")
        yield Static("", id="body")

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(2.0, self.refresh_data)

    def refresh_data(self) -> None:
        body = self.query_one("#body", Static)
        try:
            thoughts = get_bot_thoughts(limit=10)
            if not thoughts:
                # Fallback to INFO events from the daemon so the panel isn't empty
                # before the first bot writes a THOUGHT.
                thoughts = get_recent_events(level=None, limit=10)
        except Exception as e:
            body.update(f"[red]brain error: {e}[/red]")
            return

        if not thoughts:
            body.update("[dim]Awaiting daemon activity...[/dim]")
            return

        lines = []
        for t in thoughts:
            ts_str = t.ts.strftime("%H:%M:%S") if hasattr(t.ts, "strftime") else str(t.ts)
            color = {"WARN": "yellow", "ERROR": "red",
                     "INFO": "white", "THOUGHT": "magenta"}.get(t.level, "white")
            lines.append(f"[dim]{ts_str}[/dim]  [cyan]{t.source}[/cyan]  "
                         f"[{color}]{t.message}[/{color}]")
        body.update("\n".join(lines))
