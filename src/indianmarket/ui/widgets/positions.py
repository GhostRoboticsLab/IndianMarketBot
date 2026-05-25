"""Live positions table with inline sparkline column."""

from __future__ import annotations

from textual.widgets import DataTable, Static
from textual.containers import Vertical

from ..data_provider import get_positions, get_recent_prices
from ...core.indicators import sparkline


class PositionsPanel(Vertical):
    """Title + DataTable. Refreshes every 2s. Adds an inline sparkline
    column showing each ticker's last ~24 closes."""

    DEFAULT_CSS = """
    PositionsPanel { height: 1fr; border: round $accent; padding: 0 1; }
    PositionsPanel #title { content-align: center middle; color: $accent; }
    PositionsPanel DataTable { height: 1fr; }
    """

    def compose(self):
        yield Static("[bold]Live Positions[/bold]", id="title")
        yield DataTable(id="ptable", cursor_type="row", zebra_stripes=True)

    def on_mount(self) -> None:
        table = self.query_one("#ptable", DataTable)
        table.add_columns(
            "Ticker", "Qty", "Entry", "Last", "Trend", "SL", "Days", "PnL %",
        )
        self.refresh_data()
        self.set_interval(2.0, self.refresh_data)

    def refresh_data(self) -> None:
        table = self.query_one("#ptable", DataTable)
        table.clear()
        try:
            positions = get_positions()
        except Exception as e:
            table.add_row("err", str(e), "", "", "", "", "", "")
            return

        if not positions:
            table.add_row("[dim]—[/dim]", "[dim]no open positions[/dim]",
                          "", "", "", "", "", "")
            return

        for p in positions:
            last_str = f"₹{p.last:,.2f}" if p.last is not None else "—"
            pnl_str = "—"
            if p.pnl_pct is not None:
                color = "green" if p.pnl_pct >= 0 else "red"
                sign = "+" if p.pnl_pct >= 0 else ""
                pnl_str = f"[{color}]{sign}{p.pnl_pct:.2f}%[/{color}]"

            try:
                trend_values = get_recent_prices(p.ticker, limit=24)
                trend = sparkline(trend_values, width=18) if trend_values else "[dim]—[/dim]"
                if trend_values and len(trend_values) >= 2:
                    trend_color = "green" if trend_values[-1] >= trend_values[0] else "red"
                    trend = f"[{trend_color}]{trend}[/{trend_color}]"
            except Exception:
                trend = "—"

            table.add_row(
                p.ticker.replace(".NS", ""), str(p.qty),
                f"₹{p.entry:,.2f}", last_str, trend, f"₹{p.stop:,.2f}",
                str(p.days), pnl_str,
            )
