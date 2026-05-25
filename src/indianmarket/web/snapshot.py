"""Build a JSON-serialisable snapshot of the live state.

Used by REST endpoints (one slice at a time) AND the WebSocket push loop
(whole-snapshot diffs on each tick).

Pure DuckDB reads; no yfinance touches.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from ..ui.data_provider import (
    get_account_snapshot, get_allocation, get_drawdown_series,
    get_equity_curve, get_index_quotes, get_positions,
    get_recent_events, get_recent_signals, get_regime, get_trade_markers,
)


def _serialize_ts(ts) -> str | None:
    if ts is None:
        return None
    if isinstance(ts, datetime):
        return ts.isoformat()
    return str(ts)


def account_json() -> dict[str, Any]:
    snap = get_account_snapshot()
    return {
        "cash": snap.cash, "invested": snap.invested, "total": snap.total,
        "open_positions": snap.open_positions, "pnl_pct": snap.pnl_pct,
        "fx_eur_inr": snap.fx_eur_inr,
    }


def positions_json() -> list[dict]:
    return [{
        "ticker": p.ticker, "qty": p.qty, "entry": p.entry, "last": p.last,
        "stop": p.stop, "days": p.days, "pnl_pct": p.pnl_pct,
    } for p in get_positions()]


def signals_json(limit: int = 20) -> list[dict]:
    return [{
        "ts": _serialize_ts(s.ts), "bot": s.bot, "action": s.action,
        "ticker": s.ticker, "score": s.score, "price": s.price,
    } for s in get_recent_signals(limit=limit)]


def events_json(limit: int = 30) -> list[dict]:
    return [{
        "ts": _serialize_ts(e.ts), "level": e.level,
        "source": e.source, "message": e.message,
    } for e in get_recent_events(limit=limit)]


def equity_json(limit: int = 90) -> list[dict]:
    return [{"ts": _serialize_ts(t), "total": v}
            for t, v in get_equity_curve(limit=limit)]


def drawdown_json(limit: int = 90) -> list[dict]:
    return [{"ts": _serialize_ts(t), "total": tot, "drawdown_pct": dd}
            for t, tot, dd in get_drawdown_series(limit=limit)]


def trades_json(limit: int = 50) -> list[dict]:
    return [{"ts": _serialize_ts(t), "ticker": tk, "pnl_pct": pnl}
            for t, tk, pnl in get_trade_markers(limit=limit)]


def allocation_json() -> dict[str, float]:
    return get_allocation()


def quotes_json() -> dict[str, float | None]:
    return get_index_quotes()


def regime_json() -> dict[str, Any]:
    return get_regime()


def full_snapshot(*, equity_limit: int = 90, signals_limit: int = 20,
                  events_limit: int = 30) -> dict[str, Any]:
    """Whole-state snapshot for WebSocket /live pushes."""
    return {
        "ts": _serialize_ts(datetime.utcnow()),
        "account": account_json(),
        "positions": positions_json(),
        "allocation": allocation_json(),
        "signals": signals_json(limit=signals_limit),
        "events": events_json(limit=events_limit),
        "equity": equity_json(limit=equity_limit),
        "drawdown": drawdown_json(limit=equity_limit),
        "trades": trades_json(limit=50),
        "quotes": quotes_json(),
        "regime": regime_json(),
    }
