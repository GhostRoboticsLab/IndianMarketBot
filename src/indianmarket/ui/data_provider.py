"""Read-only DuckDB queries used by the Textual app.

Every query opens a fresh read-only connection — DuckDB MVCC makes this
cheap and never blocks the writer (daemon).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from ..data.store import with_connection


@dataclass
class AccountSnapshot:
    cash: float
    invested: float
    total: float
    open_positions: int
    pnl_pct: float       # vs invested
    fx_eur_inr: float | None


@dataclass
class PositionRow:
    ticker: str
    qty: int
    entry: float
    last: float | None
    stop: float
    days: int
    pnl_pct: float | None


@dataclass
class SignalRow:
    ts: datetime
    bot: str
    action: str
    ticker: str | None
    score: float | None
    price: float | None


@dataclass
class EventRow:
    ts: datetime
    level: str
    source: str
    message: str


def get_account_snapshot() -> AccountSnapshot:
    with with_connection(read_only=True) as conn:
        cash_row = conn.execute(
            "SELECT value FROM metadata WHERE key = 'paper_cash'",
        ).fetchone()
        cash = float(_safe_json(cash_row[0])) if cash_row else 0.0

        eq_row = conn.execute(
            "SELECT cash, invested, total FROM equity_history "
            "ORDER BY ts DESC LIMIT 1",
        ).fetchone()
        if eq_row:
            _, invested, total = eq_row
        else:
            invested, total = 0.0, cash

        n_pos = conn.execute("SELECT count(*) FROM positions").fetchone()[0]

        fx_row = conn.execute(
            "SELECT value FROM metadata WHERE key = 'fx_eur_inr'",
        ).fetchone()
        fx = float(_safe_json(fx_row[0])) if fx_row else None

    pnl_pct = ((total - invested) / invested * 100) if invested > 0 else 0.0
    return AccountSnapshot(
        cash=cash, invested=invested, total=total,
        open_positions=int(n_pos), pnl_pct=pnl_pct, fx_eur_inr=fx,
    )


def get_positions() -> list[PositionRow]:
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT p.ticker, p.qty, p.entry_price, p.stop_loss, p.days_held, "
            "(SELECT close FROM prices WHERE ticker = p.ticker "
            " ORDER BY ts DESC LIMIT 1) AS last_close "
            "FROM positions p",
        ).fetchall()
    out = []
    for ticker, qty, entry, sl, days, last in rows:
        last_f = float(last) if last is not None else None
        pnl_pct = ((last_f - entry) / entry * 100) if (last_f and entry) else None
        out.append(PositionRow(
            ticker=ticker, qty=int(qty), entry=float(entry),
            last=last_f, stop=float(sl), days=int(days), pnl_pct=pnl_pct,
        ))
    return out


def get_recent_signals(limit: int = 12) -> list[SignalRow]:
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT ts, bot, action, ticker, score, price FROM signals "
            "ORDER BY ts DESC LIMIT ?", (limit,),
        ).fetchall()
    return [SignalRow(ts=ts, bot=bot, action=action, ticker=ticker,
                     score=score, price=price)
            for ts, bot, action, ticker, score, price in rows]


def get_recent_events(*, level: str | None = None, limit: int = 15) -> list[EventRow]:
    with with_connection(read_only=True) as conn:
        if level:
            rows = conn.execute(
                "SELECT ts, level, source, message FROM events "
                "WHERE level = ? ORDER BY ts DESC LIMIT ?",
                (level, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT ts, level, source, message FROM events "
                "WHERE level != 'THOUGHT' "
                "ORDER BY ts DESC LIMIT ?", (limit,),
            ).fetchall()
    return [EventRow(ts=ts, level=lvl, source=src, message=msg)
            for ts, lvl, src, msg in rows]


def get_bot_thoughts(limit: int = 10) -> list[EventRow]:
    return get_recent_events(level="THOUGHT", limit=limit)


def get_equity_curve(limit: int = 90) -> list[tuple[datetime, float]]:
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT ts, total FROM equity_history "
            "ORDER BY ts DESC LIMIT ?", (limit,),
        ).fetchall()
    rows.reverse()
    return [(ts, float(total)) for ts, total in rows]


def get_allocation() -> dict[str, float]:
    """Return {sector_or_cash: INR value} for the allocation widget."""
    from ..sectors import sector_of
    with with_connection(read_only=True) as conn:
        pos_rows = conn.execute(
            "SELECT p.ticker, p.qty, "
            "(SELECT close FROM prices WHERE ticker = p.ticker "
            " ORDER BY ts DESC LIMIT 1) AS last_close, "
            "p.entry_price FROM positions p",
        ).fetchall()
        cash_row = conn.execute(
            "SELECT value FROM metadata WHERE key = 'paper_cash'",
        ).fetchone()
    cash = float(_safe_json(cash_row[0])) if cash_row else 0.0
    out: dict[str, float] = {"Cash": cash}
    for ticker, qty, last_close, entry_px in pos_rows:
        px = float(last_close) if last_close is not None else float(entry_px)
        val = qty * px
        sector = sector_of(ticker)
        out[sector] = out.get(sector, 0.0) + val
    return out


def get_recent_prices(ticker: str, limit: int = 30) -> list[float]:
    """Last N close prices for `ticker`, oldest first (for a sparkline)."""
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT close FROM prices WHERE ticker = ? "
            "ORDER BY ts DESC LIMIT ?", (ticker, limit),
        ).fetchall()
    return [float(r[0]) for r in reversed(rows) if r[0] is not None]


def get_drawdown_series(limit: int = 90) -> list[tuple[datetime, float, float]]:
    """Return (ts, total, drawdown_pct) per equity row. Drawdown is negative
    when underwater. Useful for the chart's secondary axis."""
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT ts, total FROM equity_history "
            "ORDER BY ts DESC LIMIT ?", (limit,),
        ).fetchall()
    rows.reverse()
    out = []
    peak = 0.0
    for ts, total in rows:
        total_f = float(total)
        peak = max(peak, total_f)
        dd = ((total_f - peak) / peak * 100) if peak > 0 else 0.0
        out.append((ts, total_f, dd))
    return out


def get_trade_markers(limit: int = 50) -> list[tuple[datetime, str, float]]:
    """Return (exit_ts, ticker, pnl_pct) for recent trades. The chart uses
    these to overlay ▲/▼ markers on the equity curve."""
    with with_connection(read_only=True) as conn:
        rows = conn.execute(
            "SELECT exit_ts, ticker, pnl_pct FROM trades "
            "ORDER BY exit_ts DESC LIMIT ?", (limit,),
        ).fetchall()
    rows.reverse()
    return [(ts, t, float(pnl)) for ts, t, pnl in rows]


def get_index_quotes() -> dict[str, float | None]:
    """Latest closes for Nifty 50, Bank Nifty, FX, VIX — feeds the header
    scroller. Reads from the `prices` table (the daemon's responsibility to
    keep fresh) and falls back to `metadata` for FX/VIX (those are stored
    there by the FIRE/EOD jobs)."""
    from ..universe import EUR_INR, INDIA_VIX, NIFTY_INDEX, USD_INR
    out: dict[str, float | None] = {
        "Nifty50": None, "BankNifty": None,
        "EURINR": None, "USDINR": None, "VIX": None,
    }
    with with_connection(read_only=True) as conn:
        for ticker, key in (
            (NIFTY_INDEX, "Nifty50"), ("^NSEBANK", "BankNifty"),
            (EUR_INR, "EURINR"), (USD_INR, "USDINR"),
            (INDIA_VIX, "VIX"),
        ):
            row = conn.execute(
                "SELECT close FROM prices WHERE ticker = ? "
                "ORDER BY ts DESC LIMIT 1", (ticker,),
            ).fetchone()
            if row and row[0] is not None:
                out[key] = float(row[0])

        # Metadata fallback for FX (set by FIRE job) + VIX (set by EOD scan)
        for meta_key, out_key in (("fx_eur_inr", "EURINR"), ("vix_value", "VIX")):
            if out[out_key] is None:
                m = conn.execute(
                    "SELECT value FROM metadata WHERE key = ?", (meta_key,),
                ).fetchone()
                if m:
                    val = _safe_json(m[0])
                    if isinstance(val, (int, float)):
                        out[out_key] = float(val)
    return out


def get_regime() -> dict[str, Any]:
    """Best-effort regime/breadth snapshot from metadata; daemon stamps these."""
    with with_connection(read_only=True) as conn:
        rows = {r[0]: r[1] for r in conn.execute(
            "SELECT key, value FROM metadata "
            "WHERE key IN ('regime','breadth_pct','last_scan_ts')",
        ).fetchall()}
    return {
        "regime": _safe_json(rows.get("regime")) or "unknown",
        "breadth_pct": _safe_json(rows.get("breadth_pct")),
        "last_scan_ts": _safe_json(rows.get("last_scan_ts")),
    }


def _safe_json(s) -> Any:
    if s is None:
        return None
    try:
        import json
        return json.loads(s)
    except Exception:
        return s
