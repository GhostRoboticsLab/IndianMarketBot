"""`imbot` — Typer CLI entry point."""

from __future__ import annotations

import typer

from .commands import backtest, daemon, db, dividend, fire, menu, optimize, project, serve, swing, train, ui


app = typer.Typer(
    name="imbot",
    help="IndianMarketBot — strategy core, daemon, and dashboard.",
    no_args_is_help=True,
    add_completion=False,
)

app.add_typer(fire.app, name="fire", help="Monthly F.I.R.E. allocation screener.")
app.add_typer(dividend.app, name="dividend", help="High-yield dividend snowball screener.")
app.add_typer(swing.app, name="swing", help="EOD swing-setup scanner.")
app.add_typer(project.app, name="project", help="Forward F.I.R.E. projector.")
app.add_typer(backtest.app, name="backtest", help="Historical backtests (dividend / swing).")
app.add_typer(optimize.app, name="optimize", help="Grid-search swing strategy parameters.")
app.add_typer(train.app, name="train", help="Fit the ML ranker scaffold on recent history.")
app.add_typer(daemon.app, name="daemon", help="Run the long-running scheduler (prices/signals/paper/SIP).")
app.add_typer(serve.app, name="serve", help="Unified service: daemon + REST + WebSocket + web dashboard.")
app.add_typer(ui.app, name="ui", help="Launch the Textual live dashboard.")
app.add_typer(menu.app, name="menu", help="Interactive picker (replaces legacy launcher).")
app.add_typer(db.app, name="db", help="DuckDB store: init, inspect, migrate.")


def main() -> int:
    app()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
