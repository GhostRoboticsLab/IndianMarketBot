"""`imbot menu` — interactive picker.

Replaces legacy/launcher.py. Picks a subcommand from a Rich menu, then
launches it via subprocess on this same Python interpreter.
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from dataclasses import dataclass

import typer
from rich import box
from rich.align import Align
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from .._render import console


@dataclass(frozen=True)
class _Entry:
    key: str
    label: str
    cmd: list[str]
    kind: str
    blurb: str


ENTRIES: tuple[_Entry, ...] = (
    _Entry("1", "F.I.R.E. allocation",       ["fire"],
           "[bold green]LIVE[/]",
           "Monthly Core+Alpha SIP. 40/60 in bull, 80/20 in bear."),
    _Entry("2", "Dividend snowball screen",  ["dividend"],
           "[bold green]LIVE[/]",
           "Core+Satellite screener with 200-DMA filter."),
    _Entry("3", "Swing setup scan",          ["swing"],
           "[bold green]LIVE[/]",
           "EOD V4.0 setups: MACD+RSI+20-DMA+vol, ATR stop."),
    _Entry("4", "FIRE projector",            ["project"],
           "[bold magenta]PROJECT[/]",
           "Forward 15-year cross-border FIRE math."),
    _Entry("5", "Backtest — dividend",       ["backtest", "dividend"],
           "[bold cyan]BACKTEST[/]",
           "Route 1 snowball over historical data."),
    _Entry("6", "Backtest — swing (V4.0)",   ["backtest", "swing"],
           "[bold cyan]BACKTEST[/]",
           "Route 3 alpha: ATR sizing, breadth gate, trailing stops."),
    _Entry("7", "Optimizer (grid search)",   ["optimize", "--list"],
           "[bold yellow]TUNE[/]",
           "Grid-sweep swing config to find the best params."),
    _Entry("8", "Live dashboard (Textual)",  ["ui"],
           "[bold red]LIVE[/]",
           "The big visual. Read-only DuckDB; daemon must be running."),
    _Entry("9", "Run daemon",                ["daemon"],
           "[bold red]DAEMON[/]",
           "Long-running scheduler. Ctrl+C to stop."),
    _Entry("0", "DB inspect",                ["db", "inspect"],
           "[dim]DEBUG[/]",
           "Show row counts + recent events/signals in DuckDB."),
)


def _render_menu() -> None:
    console.clear()
    console.print(
        Panel(
            Align.center(
                "\n[bold gold1]🇮🇳  imbot — UNIFIED MENU  🇮🇳[/bold gold1]\n\n"
                "[italic white]One picker, every bot. Press a number to launch.[/italic white]\n"
            ),
            box=box.DOUBLE_EDGE, border_style="gold1", padding=(1, 2),
        )
    )

    table = Table(box=box.SIMPLE_HEAVY, header_style="bold bright_cyan",
                  title="Available Commands", title_justify="center")
    table.add_column("#", justify="center", style="bold")
    table.add_column("Kind", justify="center")
    table.add_column("Command", style="bold white")
    table.add_column("Description", style="dim")
    for e in ENTRIES:
        table.add_row(e.key, e.kind, e.label, e.blurb)
    table.add_row("q", "[red]EXIT[/red]", "Quit", "")
    console.print(table)


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main() -> None:
    """Interactive picker. Pick a number, the matching `imbot <cmd>` runs."""
    while True:
        _render_menu()
        try:
            choice = Prompt.ask(
                "\n[bold cyan]Pick a bot[/bold cyan]",
                choices=[e.key for e in ENTRIES] + ["q"],
                default="1",
            )
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Goodbye.[/dim]")
            return

        if choice == "q":
            console.print("\n[dim]Goodbye.[/dim]")
            return

        entry = next((e for e in ENTRIES if e.key == choice), None)
        if entry is None:
            continue

        console.print(
            f"\n[bold green]>> launching[/bold green] [cyan]imbot "
            f"{shlex.join(entry.cmd)}[/cyan]\n",
        )
        try:
            subprocess.run([sys.executable, "-m", "indianmarket", *entry.cmd],
                           check=False)
        except KeyboardInterrupt:
            console.print("\n[yellow]Interrupted.[/yellow]")

        console.input("\n[dim]press Enter to return to menu...[/dim]")
