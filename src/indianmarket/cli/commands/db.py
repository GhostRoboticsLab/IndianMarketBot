"""`imbot db` — initialize / inspect / migrate the DuckDB store."""

from __future__ import annotations

from pathlib import Path

import typer

from .._render import console, info_panel
from ...data import store


app = typer.Typer(no_args_is_help=True, add_completion=False)


@app.command()
def init() -> None:
    """Create the DuckDB file + schema (idempotent)."""
    with store.with_connection() as _:
        pass
    info_panel(
        f"DuckDB initialised at [bold cyan]{store.db_path()}[/bold cyan].",
        title="[bold green]ready[/bold green]", border="green",
    )


@app.command()
def inspect() -> None:
    """Show row counts per table + recent events."""
    with store.with_connection(read_only=True) as conn:
        tables = [r[0] for r in conn.execute("SHOW TABLES").fetchall()]
        counts = {}
        for t in tables:
            counts[t] = conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        recent_events = conn.execute(
            "SELECT ts, level, source, message FROM events "
            "ORDER BY ts DESC LIMIT 10",
        ).fetchall()
        recent_signals = conn.execute(
            "SELECT ts, bot, action, ticker, score FROM signals "
            "ORDER BY ts DESC LIMIT 10",
        ).fetchall()

    table_summary = "\n".join(f"  • {t:<18} {n:>6}" for t, n in counts.items())
    info_panel(
        f"[bold]Row counts:[/bold]\n{table_summary}",
        title=f"[bold cyan]{store.db_path()}[/bold cyan]", border="cyan",
    )

    if recent_events:
        console.print("[bold]Recent events:[/bold]")
        for ts, level, source, msg in recent_events:
            console.print(f"  [dim]{ts}[/dim]  [magenta]{level:<7}[/magenta] "
                          f"[cyan]{source}[/cyan]  {msg}")

    if recent_signals:
        console.print("\n[bold]Recent signals:[/bold]")
        for ts, bot, action, ticker, score in recent_signals:
            score_str = f"{score:.2f}" if score is not None else "-"
            console.print(f"  [dim]{ts}[/dim]  [bold]{bot:<8}[/bold] "
                          f"[green]{action:<5}[/green] {ticker or '-':<14} score={score_str}")


@app.command("migrate-json")
def migrate_json(path: Path = typer.Argument(...,
                 help="Path to legacy virtual_account_state.json")) -> None:
    """One-time import of legacy paper-trader JSON state into DuckDB."""
    if not path.exists():
        console.print(f"[bold red]No such file:[/] {path}")
        raise typer.Exit(code=1)
    counts = store.migrate_legacy_json(path)
    pretty = ", ".join(f"{k}={v}" for k, v in counts.items())
    info_panel(
        f"Migrated [bold cyan]{path}[/bold cyan]:\n  {pretty}",
        title="[bold green]migration complete[/bold green]", border="green",
    )
