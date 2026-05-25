"""Tests for sector taxonomy + correlation-aware sizing + VIX gate."""

from __future__ import annotations

import pytest

from indianmarket.core.regime import vix_gate
from indianmarket.core.sizing import (
    check_sector_exposure, sector_exposure,
)
from indianmarket.sectors import all_sectors, sector_of


# --- sector taxonomy --------------------------------------------------------

def test_known_tickers_have_sectors():
    assert sector_of("TCS.NS") == "IT"
    assert sector_of("HDFCBANK.NS") == "Banking"
    assert sector_of("BAJFINANCE.NS") == "Finance"
    assert sector_of("ITC.NS") == "FMCG"
    assert sector_of("RELIANCE.NS") == "Energy"


def test_unknown_ticker_defaults_to_unclassified():
    assert sector_of("RANDOM.NS") == "Unclassified"


def test_all_sectors_includes_unclassified():
    assert "Unclassified" in all_sectors()


# --- check_sector_exposure --------------------------------------------------

def test_first_position_in_sector_always_allowed():
    allow, reason = check_sector_exposure(
        "HDFCBANK.NS", proposed_cost=200_000, equity=1_000_000,
        open_positions={},
    )
    assert allow
    assert reason == "Banking"


def test_blocks_when_sector_exceeds_cap():
    """Three bank positions at 10% each + a fourth would breach 30%."""
    open_pos = {
        "HDFCBANK.NS": 100_000,
        "ICICIBANK.NS": 100_000,
        "AXISBANK.NS":  100_000,
    }
    allow, reason = check_sector_exposure(
        "SBIN.NS", proposed_cost=50_000, equity=1_000_000,
        open_positions=open_pos, max_sector_pct=0.30,
    )
    assert not allow
    assert "Banking" in reason
    assert "35.0%" in reason          # 350k/1m


def test_different_sector_not_affected_by_other_caps():
    """Bank exposure shouldn't block an Auto entry."""
    open_pos = {"HDFCBANK.NS": 250_000, "ICICIBANK.NS": 50_000}
    allow, _r = check_sector_exposure(
        "MARUTI.NS", proposed_cost=200_000, equity=1_000_000,
        open_positions=open_pos,
    )
    assert allow


def test_sector_exposure_aggregates():
    pos = {
        "HDFCBANK.NS": 100_000, "ICICIBANK.NS": 50_000,
        "TCS.NS": 200_000, "RANDOM.NS": 30_000,
    }
    out = sector_exposure(pos)
    assert out["Banking"] == 150_000
    assert out["IT"] == 200_000
    assert out["Unclassified"] == 30_000


# --- VIX gate ---------------------------------------------------------------

def test_vix_below_threshold_allows():
    allow, reason = vix_gate(15.0)
    assert allow
    assert "calm" in reason


def test_vix_above_threshold_blocks():
    allow, reason = vix_gate(35.0)
    assert not allow
    assert "VIX 35" in reason


def test_vix_no_data_fails_open():
    allow, reason = vix_gate(None)
    assert allow
    assert reason == "no_data"


def test_vix_custom_threshold():
    allow, _ = vix_gate(20.0, threshold=15.0)
    assert not allow
