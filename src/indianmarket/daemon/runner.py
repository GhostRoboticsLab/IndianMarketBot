"""Daemon runner — asyncio event loop with graceful shutdown.

Single process. SIGTERM / SIGINT stop the scheduler, wait 5 s for in-flight
tasks, then exit cleanly. DuckDB writes are flushed by the transaction
context managers in each job; no explicit flush needed here.
"""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import datetime, timezone

from ..data.store import with_async_connection
from .scheduler import build_scheduler, list_jobs


log = logging.getLogger("indianmarket.daemon")


async def _bootstrap_event() -> None:
    """Mark daemon startup in events."""
    import json
    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "daemon", "daemon started",
             json.dumps({})),
        )


async def _shutdown_event() -> None:
    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "daemon", "daemon stopping", "{}"),
        )


async def run() -> None:
    """Main entrypoint. Builds the scheduler, starts it, waits for shutdown."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-5s  %(name)s  %(message)s",
    )
    log.info("imbot daemon starting")
    await _bootstrap_event()

    scheduler = build_scheduler()
    scheduler.start()

    log.info("scheduler started with %d jobs", len(scheduler.get_jobs()))
    for j in list_jobs(scheduler):
        log.info("  • %s — %s — next %s", j["id"], j["trigger"], j["next_run"])

    stop_event = asyncio.Event()

    def _signal_handler(sig: int):
        log.info("received signal %d — shutting down", sig)
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler, int(sig))

    await stop_event.wait()

    scheduler.shutdown(wait=True)
    try:
        await asyncio.wait_for(_shutdown_event(), timeout=5.0)
    except asyncio.TimeoutError:
        log.warning("shutdown event write timed out")
    log.info("imbot daemon stopped")
