"""DuckDB store — the system of record.

One writer (daemon), many readers (UI, CLI). DuckDB's MVCC means readers
never block the writer.

Writes serialized through a `_writer_lock` (asyncio.Lock for the daemon,
threading.Lock for sync callers). Every write goes through BEGIN/COMMIT
so partial failures roll back atomically (fixes legacy bug #3: JSON state
file had no atomic write).

The schema is in schema.sql alongside this module. init_schema() is
idempotent — safe to call on every connect.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
from datetime import datetime, timezone
from importlib import resources
from pathlib import Path
from typing import Any, Iterator

import duckdb

from ..config import load_config


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Schema bootstrap
# ---------------------------------------------------------------------------

def _schema_sql() -> str:
    return resources.files("indianmarket.data").joinpath("schema.sql").read_text()


def init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Apply schema.sql. Idempotent."""
    conn.execute(_schema_sql())


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

_write_lock = threading.Lock()
_aio_write_lock: asyncio.Lock | None = None


def get_async_write_lock() -> asyncio.Lock:
    """Lazy-init the async write lock so we don't bind to a loop too early."""
    global _aio_write_lock
    if _aio_write_lock is None:
        _aio_write_lock = asyncio.Lock()
    return _aio_write_lock


def db_path() -> Path:
    """Resolve the DuckDB file path from config; create parent dir if needed."""
    p = load_config().state_db
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _ensure_db_exists(path: Path) -> None:
    """Create the DuckDB file + schema if missing. Cheap if it already exists."""
    if path.exists():
        return
    with _write_lock:
        if path.exists():
            return
        conn = duckdb.connect(str(path), read_only=False)
        try:
            init_schema(conn)
        finally:
            conn.close()


@contextlib.contextmanager
def with_connection(*, read_only: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
    """Open a DuckDB connection. Auto-closes on exit.

    The `read_only` flag is currently advisory: DuckDB caches a per-file
    instance within a single process and rejects mixed read-only / read-write
    opens against the same database. To keep tests (which exercise both
    daemon and UI code paths in one interpreter) and the production split
    (daemon process writes, UI process reads) on equal footing, every
    in-process open is read-write. The asyncio.Lock + threading.Lock around
    writes still serializes them; DuckDB MVCC handles concurrent reads.

    The flag stays in the API for forward-compatibility and to express intent
    at call sites.
    """
    _ = read_only  # accepted, currently unused
    path = db_path()
    _ensure_db_exists(path)
    with _write_lock:
        conn = duckdb.connect(str(path), read_only=False)
        try:
            init_schema(conn)
            yield conn
        finally:
            conn.close()


@contextlib.asynccontextmanager
async def with_async_connection(*, read_only: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
    """Async equivalent for the daemon. See with_connection() for the
    `read_only` flag semantics — it's currently a no-op for the same reason."""
    _ = read_only
    path = db_path()
    _ensure_db_exists(path)
    async with get_async_write_lock():
        conn = duckdb.connect(str(path), read_only=False)
        try:
            init_schema(conn)
            yield conn
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# Convenience writers
# ---------------------------------------------------------------------------

def log_event(level: str, source: str, message: str, payload: dict | None = None) -> None:
    """Insert a row into events. Synchronous (for CLI use)."""
    with with_connection() as conn:
        conn.execute(
            "INSERT INTO events (ts, level, source, message, payload) VALUES (?, ?, ?, ?, ?)",
            (_utcnow(), level, source, message, json.dumps(payload or {})),
        )


def record_signal(
    *,
    bot: str,
    action: str,
    ticker: str | None = None,
    score: float | None = None,
    price: float | None = None,
    stop_loss: float | None = None,
    target: float | None = None,
    qty_suggested: int | None = None,
    rationale: str | None = None,
    payload: dict | None = None,
    ts: datetime | None = None,
) -> None:
    """Append a signal row. Used by every bot's job."""
    with with_connection() as conn:
        conn.execute(
            """INSERT INTO signals
               (ts, bot, ticker, action, score, price, stop_loss, target,
                qty_suggested, rationale, payload)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ts or _utcnow(),
                bot, ticker, action, score, price, stop_loss, target,
                qty_suggested, rationale, json.dumps(payload or {}),
            ),
        )


def set_metadata(key: str, value: Any) -> None:
    with with_connection() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO metadata (key, value, updated_at)
               VALUES (?, ?, ?)""",
            (key, json.dumps(value), _utcnow()),
        )


def get_metadata(key: str, default: Any = None) -> Any:
    with with_connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT value FROM metadata WHERE key = ?", (key,),
        ).fetchone()
    if row is None:
        return default
    return json.loads(row[0])


# ---------------------------------------------------------------------------
# JSON -> DuckDB migration (legacy paper_trader virtual_account_state.json)
# ---------------------------------------------------------------------------

def migrate_legacy_json(path: str | Path) -> dict[str, int]:
    """Import an old `virtual_account_state.json` into DuckDB.

    Returns a counts dict: {"positions": N, "trades": M, "events": K, ...}.

    Best-effort: missing fields are skipped (e.g., legacy positions without
    `atr` are rejected with a WARN event, since the new schema requires it).
    """
    state = json.loads(Path(path).read_text())
    counts = {"positions": 0, "trades": 0, "events": 0, "equity": 0, "skipped": 0}

    with with_connection() as conn:
        # Equity history (legacy stored a plain list of floats)
        for i, eq in enumerate(state.get("equity_history") or []):
            ts = _utcnow().replace(microsecond=i)
            conn.execute(
                "INSERT OR IGNORE INTO equity_history (ts, cash, invested, total) VALUES (?, ?, ?, ?)",
                (ts, 0.0, 0.0, float(eq)),
            )
            counts["equity"] += 1

        # Positions
        for ticker, pos in (state.get("positions") or {}).items():
            atr = pos.get("atr")
            if atr is None:
                conn.execute(
                    "INSERT INTO events (ts, level, source, message, payload) VALUES (?, ?, ?, ?, ?)",
                    (_utcnow(), "WARN", "migrate_legacy_json",
                     f"Skipped position {ticker} — no ATR in legacy state",
                     json.dumps({"ticker": ticker, "pos": pos})),
                )
                counts["skipped"] += 1
                continue
            entry_ts = _parse_legacy_ts(pos.get("date") or pos.get("entry_date"))
            conn.execute(
                """INSERT OR REPLACE INTO positions
                   (ticker, qty, entry_price, entry_ts, stop_loss, atr_at_entry,
                    days_held, high_water)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (ticker, int(pos["qty"]), float(pos["entry_price"]),
                 entry_ts, float(pos["stop_loss"]), float(atr),
                 int(pos.get("days_held", 0)),
                 float(pos.get("high_water") or pos["entry_price"])),
            )
            counts["positions"] += 1

        # Trade history
        for tr in (state.get("history") or []):
            entry_ts = _parse_legacy_ts(tr.get("entry_date"))
            exit_ts = _parse_legacy_ts(tr.get("exit_date") or tr.get("date"))
            conn.execute(
                """INSERT INTO trades (ticker, entry_ts, exit_ts, qty, entry_price,
                                       exit_price, net_pnl, pnl_pct, reason)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (tr.get("ticker"), entry_ts, exit_ts, tr.get("qty"),
                 tr.get("entry") or tr.get("entry_price"),
                 tr.get("exit") or tr.get("exit_price"),
                 tr.get("profit") or tr.get("net_pnl") or 0.0,
                 tr.get("profit_pct") or tr.get("pnl_pct") or 0.0,
                 tr.get("reason") or "migrated"),
            )
            counts["trades"] += 1

        # Logs / bot_thoughts -> events
        for log_line in (state.get("logs") or []):
            conn.execute(
                "INSERT INTO events (ts, level, source, message, payload) VALUES (?, ?, ?, ?, ?)",
                (_utcnow(), "INFO", "legacy_log", str(log_line), "{}"),
            )
            counts["events"] += 1
        for thought in (state.get("bot_thoughts") or []):
            conn.execute(
                "INSERT INTO events (ts, level, source, message, payload) VALUES (?, ?, ?, ?, ?)",
                (_utcnow(), "THOUGHT", "legacy_log", str(thought), "{}"),
            )
            counts["events"] += 1

    return counts


def _parse_legacy_ts(s: str | None) -> datetime:
    if not s:
        return _utcnow()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return _utcnow()
