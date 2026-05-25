"""Shared Rich rendering helpers used across CLI subcommands.

Bots in legacy/ each duplicated their own header banners + result tables. We
keep one canonical version here so the visual style is consistent.
"""

from __future__ import annotations

from rich.align import Align
from rich.box import DOUBLE_EDGE, HEAVY, SIMPLE_HEAVY
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def banner(title: str, subtitle: str = "", *, border: str = "gold1") -> None:
    body = f"\n[bold {border}]{title}[/bold {border}]\n"
    if subtitle:
        body += f"\n[italic white]{subtitle}[/italic white]\n"
    console.print(
        Panel(Align.center(body), box=DOUBLE_EDGE, border_style=border, padding=(1, 2))
    )


def info_panel(body: str, title: str, *, border: str = "cyan") -> None:
    console.print(Panel(body, title=title, border_style=border, box=HEAVY))


def make_table(title: str, columns: list[tuple[str, str | None]]) -> Table:
    """Build a Table with column (header, style) tuples. Style may be None."""
    t = Table(title=title, box=SIMPLE_HEAVY, header_style="bold bright_cyan",
              title_justify="center")
    for header, style in columns:
        if style:
            t.add_column(header, style=style)
        else:
            t.add_column(header)
    return t


def fx_line(usd_inr: float, eur_inr: float) -> None:
    console.print(
        Panel.fit(
            f"[bold cyan]💱 Live FX:[/bold cyan] 1 USD = ₹{usd_inr:,.2f}   |   "
            f"1 EUR = ₹{eur_inr:,.2f}",
            border_style="cyan",
        )
    )
