"""Tests for the DuckDB store."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from indianmarket.config import reset_config_cache


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    """Point IMBOT_HOME at a tmp dir so each test gets its own DuckDB file."""
    monkeypatch.setenv("IMBOT_HOME", str(tmp_path))
    reset_config_cache()
    # Re-import after env is set so the lazy db_path() picks it up.
    import importlib
    from indianmarket.data import store
    importlib.reload(store)
    yield store
    reset_config_cache()


def test_init_schema_creates_tables(isolated_db):
    with isolated_db.with_connection() as conn:
        tables = {r[0] for r in conn.execute("SHOW TABLES").fetchall()}
    expected = {"prices", "signals", "positions", "trades",
                "equity_history", "events", "metadata"}
    assert expected.issubset(tables)


def test_record_signal_round_trip(isolated_db):
    isolated_db.record_signal(
        bot="swing", action="BUY", ticker="HAL.NS",
        score=8, price=4500.0, stop_loss=4200.0,
        rationale="MACD cross + vol breakout",
        payload={"triggers": ["MACD", "Vol"]},
    )
    with isolated_db.with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT bot, action, ticker, score, price, stop_loss, rationale "
            "FROM signals ORDER BY ts DESC LIMIT 1",
        ).fetchall()
    assert len(rows) == 1
    bot, action, ticker, score, price, sl, rationale = rows[0]
    assert (bot, action, ticker) == ("swing", "BUY", "HAL.NS")
    assert score == 8 and price == 4500.0 and sl == 4200.0
    assert "MACD" in rationale


def test_log_event_writes_row(isolated_db):
    isolated_db.log_event("INFO", "test", "hello world", {"k": 1})
    with isolated_db.with_connection(read_only=True) as conn:
        row = conn.execute(
            "SELECT level, source, message, payload FROM events ORDER BY ts DESC LIMIT 1",
        ).fetchone()
    assert row[0] == "INFO"
    assert row[1] == "test"
    assert row[2] == "hello world"
    assert json.loads(row[3])["k"] == 1


def test_metadata_get_set_round_trip(isolated_db):
    isolated_db.set_metadata("regime", {"value": "bull", "since": "2024-01-01"})
    val = isolated_db.get_metadata("regime")
    assert val == {"value": "bull", "since": "2024-01-01"}


def test_metadata_default_when_missing(isolated_db):
    assert isolated_db.get_metadata("nonexistent", default=42) == 42


def test_migrate_legacy_json_imports_positions_and_trades(isolated_db, tmp_path):
    legacy = {
        "cash": 950_000,
        "equity_history": [1_000_000.0, 1_020_000.0],
        "positions": {
            "HAL.NS": {
                "qty": 5, "entry_price": 4000, "stop_loss": 3800, "atr": 100,
                "date": "2024-06-15 09:30:00", "days_held": 3,
            },
            "BROKEN.NS": {     # legacy position missing ATR -> should be skipped
                "qty": 1, "entry_price": 100, "stop_loss": 90,
                "date": "2024-06-15",
            },
        },
        "history": [
            {"ticker": "TCS.NS", "qty": 2, "entry": 3500, "exit": 3700,
             "profit": 400, "profit_pct": 5.71, "reason": "Trailing SL",
             "entry_date": "2024-05-01", "exit_date": "2024-05-12"},
        ],
        "logs": ["[2024-06-15] BUY 5 HAL @4000"],
        "bot_thoughts": ["found 2 setups today"],
    }
    p = tmp_path / "virtual_account_state.json"
    p.write_text(json.dumps(legacy))

    counts = isolated_db.migrate_legacy_json(p)
    assert counts["positions"] == 1
    assert counts["skipped"] == 1
    assert counts["trades"] == 1
    assert counts["equity"] == 2
    assert counts["events"] == 2          # 1 log + 1 thought

    with isolated_db.with_connection(read_only=True) as conn:
        pos = conn.execute("SELECT ticker, qty, atr_at_entry FROM positions").fetchall()
        trades = conn.execute("SELECT ticker, qty, reason FROM trades").fetchall()
    assert pos == [("HAL.NS", 5, 100.0)]
    assert len(trades) == 1
    assert trades[0][0] == "TCS.NS"


def test_concurrent_writes_serialize(isolated_db):
    """Sanity: two writes from the same thread don't deadlock."""
    isolated_db.log_event("INFO", "a", "first")
    isolated_db.log_event("INFO", "b", "second")
    with isolated_db.with_connection(read_only=True) as conn:
        n = conn.execute("SELECT count(*) FROM events").fetchone()[0]
    assert n == 2
