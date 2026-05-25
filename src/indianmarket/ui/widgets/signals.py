"""Today's signals across every bot."""

from __future__ import annotations

from textual.widgets import DataTable, Static
from textual.containers import Vertical

from ..data_provider import get_recent_signals


class SignalsPanel(Vertical):
    DEFAULT_CSS = """
    SignalsPanel { height: 1fr; border: round $accent; padding: 0 1; }
    SignalsPanel #title { content-align: center middle; color: $accent; }
    SignalsPanel DataTable { height: 1fr; }
    """

    def compose(self):
        yield Static("[bold]Signals Today[/bold]", id="title")
        yield DataTable(id="stable", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#stable", DataTable)
        table.add_columns("Time", "Bot", "Action", "Ticker", "Score", "Price")
        self.refresh_data()
        self.set_interval(10.0, self.refresh_data)

    def refresh_data(self) -> None:
        table = self.query_one("#stable", DataTable)
        table.clear()
        try:
            sigs = get_recent_signals(limit=12)
        except Exception as e:
            table.add_row("err", "", "", "", "", str(e))
            return
        if not sigs:
            table.add_row("[dim]—[/dim]", "", "", "[dim]no signals yet[/dim]",
                          "", "")
            return
        for s in sigs:
            action_color = "green" if s.action == "BUY" else (
                "red" if s.action == "SELL" else "yellow"
            )
            ts_str = s.ts.strftime("%H:%M") if hasattr(s.ts, "strftime") else str(s.ts)
            score_str = f"{s.score:.1f}" if s.score is not None else "—"
            price_str = f"₹{s.price:,.2f}" if s.price else "—"
            table.add_row(
                ts_str, s.bot,
                f"[{action_color}]{s.action}[/{action_color}]",
                (s.ticker or "—").replace(".NS", ""),
                score_str, price_str,
            )
