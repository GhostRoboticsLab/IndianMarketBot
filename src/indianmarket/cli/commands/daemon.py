"""`imbot daemon` — launch the long-running scheduler.

Convenience wrapper around `imbot-daemon` (the console_script). Useful when
you don't want to remember two binaries.
"""

from __future__ import annotations

import typer

from .._render import banner


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main() -> None:
    """Start the async daemon (prices/signals/paper_trader/SIP/health)."""
    banner(
        "🛰️  IMBOT DAEMON",
        "Cron jobs for prices, signals, paper_trader, monthly SIP. "
        "Ctrl+C to stop.",
    )
    from ...daemon.runner import run
    import asyncio
    asyncio.run(run())
