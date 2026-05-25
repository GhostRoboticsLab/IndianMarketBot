"""`imbot ui` — launch the Textual dashboard from the unified CLI."""

from __future__ import annotations

import typer


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main() -> None:
    """Start the Textual TUI dashboard (Ctrl+C to quit)."""
    from ...ui.app import run_app
    run_app()
