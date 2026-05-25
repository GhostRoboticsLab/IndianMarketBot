"""End-to-end smoke for the daemon's scheduler + paper_trader job.

Tagged `integration` — opt-in via `pytest -m integration`. Stays local: no
Yahoo network calls (we monkeypatch the relevant fetchers).
"""

from __future__ import annotations

import asyncio
import importlib
from datetime import datetime, timezone

import pandas as pd
import pytest

pytestmark = pytest.mark.integration


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("IMBOT_HOME", str(tmp_path))
    from indianmarket.config import reset_config_cache
    reset_config_cache()
    from indianmarket.data import store
    importlib.reload(store)
    yield store
    reset_config_cache()


def test_scheduler_builds_with_all_jobs(isolated_db):
    """Sanity-check the scheduler registers every expected job."""
    from indianmarket.daemon.scheduler import build_scheduler, list_jobs

    sched = build_scheduler()
    expected_ids = {
        "health_beat", "paper_tick", "prices_tick",
        "signals_swing", "signals_dividend", "signals_fire",
        "paper_eod", "monthly_sip",
    }
    actual_ids = {j.id for j in sched.get_jobs()}
    assert expected_ids == actual_ids, f"missing: {expected_ids - actual_ids}"
    # All jobs should have a sensible next_run_time on construction.
    for j in list_jobs(sched):
        assert j["trigger"], f"{j['id']} has no trigger"


@pytest.mark.asyncio
async def test_paper_tick_processes_open_position(isolated_db, monkeypatch):
    """Pre-seed a position, run one tick, verify either a stop-loss exit
    happened or the position survived with an updated trailing stop."""
    from indianmarket.daemon.jobs import paper_trader

    # Force NSE-open so the @requires_market_open decorator lets us through.
    monkeypatch.setattr(
        "indianmarket.data.market_calendar.is_open", lambda *_a, **_kw: True,
    )

    # Seed: cash + one position deep in the red (close < stop).
    isolated_db.set_metadata("paper_cash", 500_000.0)
    with isolated_db.with_connection() as conn:
        conn.execute(
            """INSERT INTO positions
               (ticker, qty, entry_price, entry_ts, stop_loss, atr_at_entry,
                days_held, high_water)
               VALUES ('HAL.NS', 10, 4500.0, ?, 4400.0, 80.0, 5, 4500.0)""",
            (datetime.now(timezone.utc),),
        )

    # Force the live quote below the stop -> tick should exit.
    async def _fake_quotes(tickers, **_kw):
        return {t: 4000.0 for t in tickers}
    monkeypatch.setattr("indianmarket.data.yahoo.fetch_quotes_async", _fake_quotes)

    await paper_trader.tick()

    with isolated_db.with_connection(read_only=True) as conn:
        pos = conn.execute("SELECT count(*) FROM positions").fetchone()[0]
        trades = conn.execute("SELECT count(*) FROM trades").fetchone()[0]
        equity_rows = conn.execute("SELECT count(*) FROM equity_history").fetchone()[0]
    assert pos == 0, "position should have been stopped out"
    assert trades == 1, "exactly one trade should have been recorded"
    assert equity_rows >= 1, "an equity snapshot should have been written"


@pytest.mark.asyncio
async def test_monthly_sip_deposits_force(isolated_db, monkeypatch):
    """Verify the SIP job actually deposits when forced."""
    from indianmarket.daemon.jobs import monthly_sip

    async def _fake_fx(**_kw):
        return 83.0, 90.0
    monkeypatch.setattr("indianmarket.data.yahoo.fetch_fx_rates_async", _fake_fx)

    isolated_db.set_metadata("paper_cash", 100.0)
    deposit = await monthly_sip.deposit_monthly_sip(force=True)
    assert deposit > 0
    cash = float(isolated_db.get_metadata("paper_cash"))
    # Default SIP is €500 * fallback FX 90.0 = ₹45,000
    assert cash == pytest.approx(100.0 + 500 * 90.0)
