"""Top-of-screen status bar.

Renders: bot name + datetime + LIVE/STALE indicator + account quick-stats.
"""

from __future__ import annotations

from datetime import datetime

import pytz
from textual.widgets import Static

from ..data_provider import get_account_snapshot
from ...data.market_calendar import IST, is_open


class HeaderBar(Static):
    """One-line status header. Refreshes every second."""

    DEFAULT_CSS = """
    HeaderBar {
        height: 3;
        padding: 0 2;
        background: $boost;
        color: $text;
        content-align: center middle;
        border: round $accent;
    }
    """

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(1.0, self.refresh_data)

    def refresh_data(self) -> None:
        try:
            snap = get_account_snapshot()
        except Exception as e:
            self.update(f"[red]header error: {e}[/red]")
            return

        now_ist = datetime.now(IST)
        live = "[bold green]● LIVE[/bold green]" if is_open(now_ist) else "[dim]○ CLOSED[/dim]"
        time_str = now_ist.strftime("%a %d %b %Y · %H:%M:%S IST")

        pnl_color = "green" if snap.pnl_pct >= 0 else "red"
        pnl_sign = "+" if snap.pnl_pct >= 0 else ""
        fx_str = f"€=₹{snap.fx_eur_inr:.2f}" if snap.fx_eur_inr else "€=₹—"

        self.update(
            f"[bold gold1]🇮🇳  IndianMarketBot[/bold gold1]  "
            f"[dim]·[/dim]  {time_str}  [dim]·[/dim]  {live}  [dim]·[/dim]  "
            f"[bold]Equity ₹{snap.total:,.0f}[/bold] "
            f"([{pnl_color}]{pnl_sign}{snap.pnl_pct:.2f}%[/{pnl_color}])  "
            f"Cash ₹{snap.cash:,.0f}  "
            f"Open [bold]{snap.open_positions}[/bold]  "
            f"FX {fx_str}"
        )
