"""Indian transaction cost model for delivery-based equity trades.

Models the actual fee stack as charged in 2026 by a typical discount broker
(Zerodha-style): STT, exchange transaction charges, GST, stamp duty, SEBI
turnover fee. Replaces the legacy flat 0.2% round-trip estimate.

For swing trades (≥1 day hold) we treat every fill as a delivery trade.
Intraday rates differ (STT only on sell, lower) and aren't modelled here —
the swing engine never closes within a day.

All percentages are *of trade value*; flat fees are absolute INR.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    """Per-side fees for delivery trades. Defaults match Zerodha 2026."""
    # Securities Transaction Tax (delivery)
    stt_buy_pct: float = 0.001          # 0.1%
    stt_sell_pct: float = 0.001         # 0.1%
    # NSE transaction charges
    exchange_pct: float = 0.0000345     # 0.00345% per side
    # Stamp duty (buy side only)
    stamp_duty_buy_pct: float = 0.00015    # 0.015%
    # SEBI turnover fee
    sebi_pct: float = 0.000001          # ₹10 per crore = 0.0001%
    # Flat brokerage (Zerodha: ₹0 delivery; many brokers 0.5%). Set per broker.
    brokerage_flat_inr: float = 0.0
    brokerage_pct: float = 0.0
    brokerage_cap_inr: float = 20.0     # cap for percent brokers
    # GST: 18% on (brokerage + exchange + SEBI)
    gst_pct: float = 0.18


@dataclass(frozen=True)
class CostBreakdown:
    stt: float
    exchange: float
    stamp_duty: float
    sebi: float
    brokerage: float
    gst: float

    @property
    def total(self) -> float:
        return self.stt + self.exchange + self.stamp_duty + self.sebi \
               + self.brokerage + self.gst


def buy_cost(trade_value: float, model: CostModel = CostModel()) -> CostBreakdown:
    """All-in cost to BUY `trade_value` INR worth of shares (delivery)."""
    if trade_value <= 0:
        return CostBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    stt = trade_value * model.stt_buy_pct
    exchange = trade_value * model.exchange_pct
    stamp = trade_value * model.stamp_duty_buy_pct
    sebi = trade_value * model.sebi_pct
    brokerage = _broker_fee(trade_value, model)
    gst = (brokerage + exchange + sebi) * model.gst_pct
    return CostBreakdown(stt, exchange, stamp, sebi, brokerage, gst)


def sell_cost(trade_value: float, model: CostModel = CostModel()) -> CostBreakdown:
    """All-in cost to SELL `trade_value` INR (delivery). No stamp duty on sell."""
    if trade_value <= 0:
        return CostBreakdown(0.0, 0.0, 0.0, 0.0, 0.0, 0.0)

    stt = trade_value * model.stt_sell_pct
    exchange = trade_value * model.exchange_pct
    stamp = 0.0
    sebi = trade_value * model.sebi_pct
    brokerage = _broker_fee(trade_value, model)
    gst = (brokerage + exchange + sebi) * model.gst_pct
    return CostBreakdown(stt, exchange, stamp, sebi, brokerage, gst)


def round_trip_cost(trade_value: float, model: CostModel = CostModel()) -> float:
    """Total fees for a buy + sell of equal value. The most common quantity."""
    return buy_cost(trade_value, model).total + sell_cost(trade_value, model).total


def round_trip_pct(trade_value: float = 100_000, model: CostModel = CostModel()) -> float:
    """Round-trip cost expressed as a percentage of trade value."""
    if trade_value <= 0:
        return 0.0
    return (round_trip_cost(trade_value, model) / trade_value) * 100


def _broker_fee(trade_value: float, model: CostModel) -> float:
    pct = trade_value * model.brokerage_pct
    if model.brokerage_pct > 0:
        pct = min(pct, model.brokerage_cap_inr)
    return model.brokerage_flat_inr + pct
