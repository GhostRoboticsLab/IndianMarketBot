"""Bottom-bar account / regime status."""

from __future__ import annotations

from textual.widgets import Static

from ..data_provider import get_account_snapshot, get_regime
from ...data.market_calendar import IST, is_open
from datetime import datetime


class StatusBar(Static):
    """Compact bottom bar with regime, breadth, next-scheduled-job."""

    DEFAULT_CSS = """
    StatusBar { height: 1; padding: 0 1; color: $text; background: $surface; }
    """

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(5.0, self.refresh_data)

    def refresh_data(self) -> None:
        try:
            r = get_regime()
            snap = get_account_snapshot()
        except Exception as e:
            self.update(f"[red]status error: {e}[/red]")
            return

        regime = (r.get("regime") or "unknown").upper()
        regime_color = "green" if regime == "BULL" else (
            "red" if regime == "BEAR" else "yellow"
        )
        breadth = r.get("breadth_pct")
        breadth_str = f"{breadth * 100:.0f}%" if isinstance(breadth, (int, float)) else "—"

        nse_state = "OPEN" if is_open() else "CLOSED"
        nse_color = "green" if nse_state == "OPEN" else "red"

        self.update(
            f"Regime [{regime_color}]{regime}[/{regime_color}]  "
            f"·  Breadth {breadth_str}  ·  "
            f"NSE [{nse_color}]{nse_state}[/{nse_color}]  ·  "
            f"Total ₹{snap.total:,.0f}  ·  "
            f"[dim]press [/dim][bold]?[/bold][dim] for help[/dim]"
        )
