"""Heartbeat job — writes an INFO row every N seconds so the UI knows
the daemon is alive.

Replaces the implicit liveness check that legacy paper_trader had (none).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ..data.store import with_async_connection


async def heartbeat() -> None:
    """Write a single heartbeat row to events."""
    import json
    payload = json.dumps({"pid": _pid()})
    async with with_async_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc), "INFO", "health", "heartbeat", payload),
        )


def _pid() -> int:
    import os
    return os.getpid()
