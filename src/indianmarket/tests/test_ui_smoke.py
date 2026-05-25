"""Textual UI smoke tests.

Use Textual's Pilot to launch the app headlessly, let widgets mount, and
verify nothing crashes on an empty DuckDB. Tagged integration.
"""

from __future__ import annotations

import importlib

import pytest


pytestmark = pytest.mark.integration


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    monkeypatch.setenv("IMBOT_HOME", str(tmp_path))
    from indianmarket.config import reset_config_cache
    reset_config_cache()
    from indianmarket.data import store
    importlib.reload(store)
    # Ensure DB exists with empty tables.
    with store.with_connection() as _:
        pass
    yield store
    reset_config_cache()


@pytest.mark.asyncio
async def test_app_mounts_and_widgets_refresh(isolated_db):
    """App should mount, every widget's refresh_data should run cleanly."""
    from indianmarket.ui.app import IndianMarketApp

    app = IndianMarketApp()
    async with app.run_test(size=(140, 50)) as pilot:
        # Let widgets do their first refresh
        await pilot.pause(0.2)
        # Manually trigger the global refresh action
        await pilot.press("r")
        await pilot.pause(0.2)
        # Nothing crashed if we got here.
        assert app.title == "IndianMarketBot — Live Dashboard"


@pytest.mark.asyncio
async def test_app_handles_populated_db(isolated_db):
    """Seed some signals + a position; UI should render them without errors."""
    from datetime import datetime, timezone

    from indianmarket.data.store import record_signal, set_metadata
    from indianmarket.ui.app import IndianMarketApp

    set_metadata("paper_cash", 950_000.0)
    record_signal(bot="swing", action="BUY", ticker="HAL.NS",
                  score=8, price=4500, stop_loss=4200,
                  rationale="MACD cross, vol")
    record_signal(bot="dividend", action="BUY", ticker="ITC.NS",
                  score=5.4, price=420, rationale="Core")

    with isolated_db.with_connection() as conn:
        conn.execute(
            """INSERT INTO positions
               (ticker, qty, entry_price, entry_ts, stop_loss, atr_at_entry,
                days_held, high_water)
               VALUES ('HAL.NS', 12, 4210, ?, 4100, 80, 3, 4582)""",
            (datetime.now(timezone.utc),),
        )

    app = IndianMarketApp()
    async with app.run_test(size=(140, 50)) as pilot:
        await pilot.pause(0.3)
        await pilot.press("r")
        await pilot.pause(0.3)
        # Verify the positions widget actually has the seeded ticker visible
        # by inspecting its DataTable row count.
        from indianmarket.ui.widgets.positions import PositionsPanel
        panel = next(iter(app.query(PositionsPanel)))
        panel.refresh_data()
        table = panel.query_one("#ptable")
        assert table.row_count >= 1
