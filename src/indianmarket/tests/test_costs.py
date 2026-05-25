"""Tests for indianmarket.core.costs (Indian transaction cost model)."""

from __future__ import annotations

import pytest

from indianmarket.core.costs import (
    CostModel, buy_cost, round_trip_cost, round_trip_pct, sell_cost,
)


def test_buy_cost_breakdown_sums_correctly():
    b = buy_cost(100_000)
    # 0.1% STT + 0.00345% exchange + 0.015% stamp + 0.0001% SEBI + 0% brokerage
    # + GST on (brokerage + exchange + SEBI)
    expected_stt = 100.0
    expected_exch = 3.45
    expected_stamp = 15.0
    expected_sebi = 0.1
    expected_gst = (0.0 + expected_exch + expected_sebi) * 0.18
    expected_total = expected_stt + expected_exch + expected_stamp + expected_sebi + expected_gst
    assert b.stt == pytest.approx(expected_stt, rel=1e-3)
    assert b.exchange == pytest.approx(expected_exch, rel=1e-3)
    assert b.stamp_duty == pytest.approx(expected_stamp, rel=1e-3)
    assert b.sebi == pytest.approx(expected_sebi, rel=1e-3)
    assert b.gst == pytest.approx(expected_gst, rel=1e-3)
    assert b.total == pytest.approx(expected_total, rel=1e-3)


def test_sell_cost_excludes_stamp_duty():
    s = sell_cost(100_000)
    assert s.stamp_duty == 0.0
    # STT same as buy in this model, but no stamp on sell
    assert s.stt == pytest.approx(100.0, rel=1e-3)


def test_round_trip_pct_in_reasonable_range():
    """Round-trip on ₹100,000 should land between 0.18% and 0.30%."""
    pct = round_trip_pct(100_000)
    assert 0.18 <= pct <= 0.30


def test_zero_value_is_zero_cost():
    assert buy_cost(0).total == 0.0
    assert sell_cost(-100).total == 0.0


def test_full_service_broker_costs_more_than_discount():
    """Full-service broker (0.5% brokerage) should cost much more round-trip."""
    discount = CostModel()
    full = CostModel(brokerage_pct=0.005, brokerage_cap_inr=10_000)
    assert round_trip_cost(100_000, model=full) > round_trip_cost(100_000, model=discount)
