"""Top ticker bar: scrolling Nifty / BankNifty / FX / VIX line.

A single-row Static widget that re-renders every second with the latest
index/FX/VIX values from DuckDB. Each value gets coloured by whether it's
above/below its previous value (we cache the last reading to flag direction).
"""

from __future__ import annotations

from textual.widgets import Static

from ..data_provider import get_index_quotes


class TickerBar(Static):

    DEFAULT_CSS = """
    TickerBar {
        height: 1;
        padding: 0 1;
        background: $boost;
        color: $text;
        content-align: center middle;
    }
    """

    _last: dict[str, float] = {}

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(5.0, self.refresh_data)

    def refresh_data(self) -> None:
        try:
            q = get_index_quotes()
        except Exception as e:
            self.update(f"[red]ticker error: {e}[/red]")
            return

        cells = []
        for key, label, fmt in (
            ("Nifty50",   "Nifty",     "{:,.0f}"),
            ("BankNifty", "BankNifty", "{:,.0f}"),
            ("EURINR",    "EUR/INR",   "{:.2f}"),
            ("USDINR",    "USD/INR",   "{:.2f}"),
            ("VIX",       "VIX",       "{:.2f}"),
        ):
            val = q.get(key)
            if val is None:
                cells.append(f"[dim]{label} —[/dim]")
                continue
            prev = self._last.get(key)
            arrow = ""
            color = "white"
            if prev is not None:
                if val > prev:
                    arrow, color = "▲", "green"
                elif val < prev:
                    arrow, color = "▼", "red"
            self._last[key] = val
            value_str = fmt.format(val)
            cells.append(
                f"[bold]{label}[/bold] [{color}]{value_str}{arrow}[/{color}]"
            )
        self.update("   ·   ".join(cells))
