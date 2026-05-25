"""`imbot serve` — daemon + FastAPI + WebSocket in one process.

Single asyncio loop runs both:
  - APScheduler with all 8 daemon jobs
  - Uvicorn ASGI server (FastAPI app from indianmarket.web.app:build_app)

REST + WS at http://localhost:8000, dashboard at /.

Auth: set `IMBOT_AUTH_TOKEN` env var to require Bearer tokens.
"""

from __future__ import annotations

import asyncio
import logging
import signal

import typer
import uvicorn

from .._render import banner, console


app = typer.Typer(no_args_is_help=False, add_completion=False)


@app.callback(invoke_without_command=True)
def main(
    host: str = typer.Option("0.0.0.0", "--host", help="Bind address"),
    port: int = typer.Option(8000, "--port", help="Bind port"),
    daemon: bool = typer.Option(
        True, "--daemon/--no-daemon",
        help="Run the scheduler in-process (default). --no-daemon serves "
             "REST/WS only — pair with `imbot daemon` running separately.",
    ),
) -> None:
    """Run the unified service (daemon + REST + WebSocket + dashboard)."""
    banner(
        "🛰️  IMBOT SERVE",
        f"FastAPI on http://{host}:{port}{'  ·  scheduler in-process' if daemon else ''}",
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-5s  %(name)s  %(message)s",
    )

    asyncio.run(_run(host=host, port=port, with_daemon=daemon))


async def _run(*, host: str, port: int, with_daemon: bool) -> None:
    from ...web.app import build_app

    fastapi_app = build_app()

    # Build the uvicorn server. We control the lifecycle ourselves so we can
    # cohabit with the APScheduler scheduler on one event loop.
    uv_config = uvicorn.Config(
        fastapi_app, host=host, port=port, log_level="info", loop="asyncio",
        access_log=False,
    )
    server = uvicorn.Server(uv_config)

    scheduler = None
    bootstrap_task = None
    if with_daemon:
        from ...daemon.scheduler import build_scheduler
        from ...daemon.runner import _bootstrap_event

        scheduler = build_scheduler()
        scheduler.start()
        bootstrap_task = asyncio.create_task(_bootstrap_event())
        console.print(
            f"[bold green]scheduler[/] started with {len(scheduler.get_jobs())} jobs"
        )

    stop_event = asyncio.Event()

    def _on_signal(sig: int):
        console.print(f"[yellow]received signal {sig} — shutting down[/]")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _on_signal, int(sig))

    # Run the server until stop is signalled. Uvicorn's server.serve() handles
    # graceful shutdown when its should_exit flag is flipped.
    server_task = asyncio.create_task(server.serve())
    stop_task = asyncio.create_task(stop_event.wait())

    done, pending = await asyncio.wait(
        {server_task, stop_task}, return_when=asyncio.FIRST_COMPLETED,
    )

    # Tell uvicorn to stop, then wait for it.
    server.should_exit = True
    for t in pending:
        with __import__("contextlib").suppress(BaseException):
            await t

    if scheduler is not None:
        scheduler.shutdown(wait=True)
        console.print("[green]scheduler stopped[/]")
    if bootstrap_task is not None:
        bootstrap_task.cancel()
    console.print("[green]imbot serve stopped[/]")
