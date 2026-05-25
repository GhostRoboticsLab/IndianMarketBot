"""Allocation panel — horizontal stacked bar of cash + sector exposure.

plotext doesn't have a clean pie chart, so we render a normalized stacked
horizontal bar: each segment is one sector's share of total equity, colour-
coded. Cash is always first (gray).
"""

from __future__ import annotations

from textual.widgets import Static
from textual.containers import Vertical

from ..data_provider import get_allocation


# 16-colour palette; cycles if sectors > 16.
_PALETTE = (
    "bright_blue", "bright_cyan", "green", "yellow", "magenta",
    "red", "blue", "cyan", "bright_green", "bright_yellow",
    "bright_magenta", "bright_red", "white", "bright_white",
)


def _sector_colour(name: str) -> str:
    if name == "Cash":
        return "bright_black"
    return _PALETTE[hash(name) % len(_PALETTE)]


class AllocationPanel(Vertical):
    """Title + stacked bar + legend. Refreshes every 5s."""

    DEFAULT_CSS = """
    AllocationPanel { height: 1fr; border: round $accent; padding: 0 1; }
    AllocationPanel #title { content-align: center middle; color: $accent; }
    AllocationPanel #body  { padding: 0 1; }
    """

    def compose(self):
        yield Static("[bold]Allocation[/bold] [dim](by sector)[/dim]", id="title")
        yield Static("", id="body")

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(5.0, self.refresh_data)

    def refresh_data(self) -> None:
        body = self.query_one("#body", Static)
        try:
            alloc = get_allocation()
        except Exception as e:
            body.update(f"[red]allocation error: {e}[/red]")
            return

        if not alloc:
            body.update("[dim]No allocation data yet.[/dim]")
            return

        total = sum(alloc.values())
        if total <= 0:
            body.update("[dim]Total equity = 0.[/dim]")
            return

        bar_width = max(20, self.size.width - 8)

        # Sort sectors largest first, cash always last for visual stability
        items = sorted(
            ((k, v) for k, v in alloc.items()),
            key=lambda kv: (kv[0] == "Cash", -kv[1]),
        )

        # Build the stacked bar
        bar_chars = []
        for name, val in items:
            pct = val / total
            n = max(1 if pct > 0.005 else 0, int(round(pct * bar_width)))
            colour = _sector_colour(name)
            bar_chars.append(f"[on {colour}]" + " " * n + f"[/on {colour}]")

        # Build legend (2 columns)
        legend_lines = []
        line = ""
        for i, (name, val) in enumerate(items):
            pct = (val / total) * 100
            colour = _sector_colour(name)
            entry = f"[{colour}]██[/{colour}] {name:<13} {pct:>5.1f}%"
            line += entry + "   "
            if (i + 1) % 2 == 0:
                legend_lines.append(line.rstrip())
                line = ""
        if line:
            legend_lines.append(line.rstrip())

        bar = "".join(bar_chars)
        body.update(bar + "\n\n" + "\n".join(legend_lines)
                    + f"\n\n[dim]Total ₹{total:,.0f}[/dim]")
