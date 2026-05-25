"""`imbot train` — fit the ML ranker scaffold on recent history.

This is the foundation. It downloads ~2 years of OHLCV for the swing
universe, builds a (features, forward-return) training set, fits a logistic
regression ranker, and writes the model to `${IMBOT_HOME}/model.json`.

The scaffold's accuracy ceiling is limited — for a real edge, swap
`fit_ranker` for xgboost / lightgbm and feed it richer features.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import typer
from rich.progress import track

from ...config import load_config
from ...core.indicators import precalc_technicals
from ...core.ml_ranker import build_training_set, fit_ranker, save_model
from ...data import yahoo
from ...universe import FNO_UNIVERSE
from .._render import banner, console, info_panel


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    years: int = typer.Option(2, "--years", "-y",
                              help="History window to train on"),
    forward_days: int = typer.Option(15, "--forward", "-f",
                                     help="Forward-return horizon for labels"),
    threshold: float = typer.Option(5.0, "--threshold", "-t",
                                    help="Forward-return % threshold for positive class"),
    out: Path = typer.Option(None, "--out", "-o",
                             help="Output path; defaults to ${IMBOT_HOME}/model.json"),
) -> None:
    """Train the ML ranker scaffold and save it as JSON."""
    cfg = load_config()
    output = out or (cfg.state_db.parent / "model.json")

    banner(
        "🤖  IMBOT ML RANKER · TRAINING",
        f"{years}y window · {forward_days}-day forward returns · "
        f"label = forward ≥ {threshold:.1f}%",
    )

    # 1. Download
    end = pd.Timestamp.now()
    start = end - pd.DateOffset(years=years + 1)
    tech = {}
    for t in track(FNO_UNIVERSE, description="Downloading + precalc..."):
        df = yahoo.fetch_history_sync(
            t, start=start.strftime("%Y-%m-%d"), end=end.strftime("%Y-%m-%d"),
        )
        if df is None or df.empty:
            continue
        tech[t] = precalc_technicals(df)

    console.print(f"[dim]Loaded {len(tech)} tickers[/dim]")

    # 2. Build training set
    X, y = build_training_set(
        tech, forward_days=forward_days, label_threshold_pct=threshold,
    )
    if X.size == 0:
        console.print("[bold red]No training rows — bailing.[/]")
        raise typer.Exit(code=1)

    pos = int(y.sum())
    console.print(f"[dim]Training rows: {len(X)}  ·  positive: {pos} ({pos/len(y)*100:.1f}%)[/dim]")

    # 3. Fit
    console.print("[yellow]Fitting logistic ranker (numpy)...[/]")
    model = fit_ranker(X, y)

    # 4. Save
    saved = save_model(model, output)

    info_panel(
        f"Model saved: [bold cyan]{saved}[/]\n\n"
        f"To use this in the swing engine, set "
        f"[bold]IMBOT_ML__MODEL_PATH={saved}[/] and pass --use-ml on the "
        f"backtest command (wiring lands in the next training session — "
        f"this is the scaffold).\n\n"
        f"For a real edge, swap fit_ranker for xgboost / lightgbm.",
        title="[bold green]ranker ready[/]", border="green",
    )
