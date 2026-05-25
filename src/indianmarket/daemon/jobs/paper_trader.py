"""Paper-trader state machine — runs every 60s during NSE hours.

Reads `positions` from DuckDB, fetches live closes for those tickers,
updates trailing stops, evaluates exits, records trades. Entries happen
in a separate EOD job (after a daily swing scan).

Fixes legacy paper_trader bugs:
  #1 — monthly SIP refill (separate job in monthly_sip.py)
  #2 — NSE hours gating (via @requires_market_open)
  #3 — atomic state writes (DuckDB transactions)
  #4 — yfinance timeouts (data.yahoo.fetch_*_async)
  #5 — runaway winners (time-stop now fires on winners too)
  #6 — missing ATR (schema NOT NULL + skipping on migrate)
  #7 — retry/backoff on transient failures
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from ...config import load_config
from ...core.costs import buy_cost
from ...core.indicators import atr as atr_fn
from ...core.regime import market_breadth, nifty_regime, vix_gate
from ...core.sizing import apply_position_sizing, check_sector_exposure
from ...core.swing import swing_setup
from ...data import yahoo
from ...data.market_calendar import requires_market_open
from ...data.store import get_metadata, set_metadata, with_async_connection
from ...universe import FNO_UNIVERSE, INDIA_VIX, NIFTY_INDEX


log = logging.getLogger("indianmarket.jobs.paper")


@requires_market_open
async def tick() -> None:
    """Per-minute tick during NSE hours.

    1. Pull live prices for all open positions.
    2. Ratchet trailing stops upward, increment days_held (once per UTC day).
    3. Exit on (a) close ≤ stop_loss, (b) days_held ≥ TIME_STOP_DAYS (any P&L).
    """
    cfg = load_config()
    risk = cfg["risk"]

    async with with_async_connection() as conn:
        rows = conn.execute(
            "SELECT ticker, qty, entry_price, entry_ts, stop_loss, "
            "atr_at_entry, days_held, high_water FROM positions",
        ).fetchall()

    if not rows:
        return

    open_tickers = [r[0] for r in rows]
    quotes = await yahoo.fetch_quotes_async(open_tickers)

    today = datetime.now(timezone.utc).date().isoformat()
    last_increment = get_metadata("paper_last_days_increment")

    async with with_async_connection() as conn:
        for ticker, qty, entry_px, entry_ts, sl, atr_e, days, high_water in rows:
            close = quotes.get(ticker)
            if close is None:
                continue

            # Once-a-day increment of days_held
            if last_increment != today:
                days = (days or 0) + 1

            high_water = max(high_water or entry_px, close)

            # Ratchet trailing stop
            new_sl = close - risk["atr_multiplier"] * atr_e
            if new_sl > sl:
                sl = new_sl

            exit_reason: str | None = None
            if close <= sl:
                exit_reason = "Trailing SL"
            elif days >= risk["time_stop_days"]:
                exit_reason = "Time stop"

            if exit_reason:
                from ...core.costs import sell_cost
                revenue = qty * close
                cost_basis = qty * entry_px
                tax = sell_cost(revenue).total
                net = revenue - tax
                profit = net - cost_basis
                pnl_pct = (profit / cost_basis * 100) if cost_basis else 0.0

                # Move cash, record trade, remove position
                cash = float(get_metadata("paper_cash", default=0.0) or 0.0)
                set_metadata("paper_cash", cash + net)

                conn.execute(
                    "INSERT INTO trades (ticker, entry_ts, exit_ts, qty, "
                    "entry_price, exit_price, net_pnl, pnl_pct, reason) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (ticker, entry_ts, datetime.now(timezone.utc), qty,
                     entry_px, close, profit, pnl_pct, exit_reason),
                )
                conn.execute("DELETE FROM positions WHERE ticker = ?", (ticker,))
                conn.execute(
                    "INSERT INTO events (ts, level, source, message, payload) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (datetime.now(timezone.utc), "INFO", "paper_trader",
                     f"EXIT {ticker} @ ₹{close:.2f} — {exit_reason} "
                     f"({pnl_pct:+.2f}%)", json.dumps({"trade_pnl": profit})),
                )
            else:
                conn.execute(
                    "UPDATE positions SET stop_loss = ?, days_held = ?, "
                    "high_water = ? WHERE ticker = ?",
                    (sl, days, high_water, ticker),
                )

    set_metadata("paper_last_days_increment", today)
    await _update_equity_snapshot()


@requires_market_open
async def eod_scan() -> None:
    """End-of-day: scan for swing setups, enter top-N respecting limits."""
    cfg = load_config()
    risk = cfg["risk"]
    regime_cfg = cfg.get("regime", {})
    corr_cfg = cfg.get("risk_correlation", {})

    nifty = await yahoo.fetch_history_async(NIFTY_INDEX, period="6mo")
    if nifty is None or nifty.empty:
        return

    # Regime + breadth gating
    regime = nifty_regime(nifty["Close"], dma_window=20)
    if regime == "bear":
        log.info("paper_trader.eod_scan: bear regime, no new entries")
        return

    # India VIX gate — refuse entries if vol is elevated
    vix_hist = await yahoo.fetch_history_async(INDIA_VIX, period="5d")
    vix_value = None
    if vix_hist is not None and not vix_hist.empty:
        vix_value = float(vix_hist["Close"].iloc[-1])
    allow_vix, vix_reason = vix_gate(
        vix_value, threshold=regime_cfg.get("vix_block_threshold", 25.0),
    )
    set_metadata("vix_value", vix_value)
    set_metadata("vix_reason", vix_reason)
    if not allow_vix:
        log.info("paper_trader.eod_scan: VIX gate blocked entries (%s)", vix_reason)
        async with with_async_connection() as conn:
            conn.execute(
                "INSERT INTO events (ts, level, source, message, payload) "
                "VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc), "WARN", "paper_trader",
                 f"No new entries — {vix_reason}", "{}"),
            )
        return

    # Build breadth panel
    histories: dict[str, "pd.DataFrame"] = {}
    for t in FNO_UNIVERSE:
        h = await yahoo.fetch_history_async(t, period="1y")
        if h is not None and not h.empty:
            histories[t] = h

    import pandas as pd
    breadth_panel = pd.DataFrame(
        {t: h["Close"] for t, h in histories.items()},
    )
    if not market_breadth(breadth_panel, threshold=cfg["regime"]["breadth_threshold"]):
        log.info("paper_trader.eod_scan: breadth fail, no new entries")
        return

    # Current open + cash
    async with with_async_connection() as conn:
        n_open = conn.execute("SELECT count(*) FROM positions").fetchone()[0]
        open_tickers = {r[0] for r in conn.execute(
            "SELECT ticker FROM positions").fetchall()}
    if n_open >= risk["max_positions"]:
        return

    cash = float(get_metadata("paper_cash", default=0.0) or 0.0)
    if cash < 10_000:
        return

    setups = []
    for t, h in histories.items():
        if t in open_tickers:
            continue
        h.name = t
        s = swing_setup(h, nifty_close=nifty["Close"])
        if s is not None:
            setups.append(s)
    setups.sort(key=lambda s: s.score, reverse=True)

    # Compute equity for sizing (cash + MTM of positions)
    quotes = await yahoo.fetch_quotes_async(list(open_tickers)) if open_tickers else {}
    async with with_async_connection() as conn:
        rows = conn.execute(
            "SELECT ticker, qty FROM positions").fetchall()
    equity = cash + sum(qty * quotes.get(t, 0.0) for t, qty in rows)

    open_mtm = {t: qty * quotes.get(t, 0.0) for t, qty in rows}
    max_sector_pct = corr_cfg.get("max_sector_pct", 0.30)

    async with with_async_connection() as conn:
        for s in setups:
            if n_open >= risk["max_positions"]:
                break
            qty = apply_position_sizing(
                equity=equity, risk_per_share=s.risk_per_share, price=s.price,
                risk_pct=risk["risk_per_trade_pct"],
                max_capital_pct=risk["max_capital_per_trade_pct"],
            )
            if qty <= 0:
                continue
            cost = qty * s.price
            # Sector / correlation cap
            allow_sector, sector_reason = check_sector_exposure(
                s.ticker, proposed_cost=cost, equity=equity,
                open_positions=open_mtm, max_sector_pct=max_sector_pct,
            )
            if not allow_sector:
                conn.execute(
                    "INSERT INTO events (ts, level, source, message, payload) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (datetime.now(timezone.utc), "INFO", "paper_trader",
                     f"Skipped {s.ticker} — {sector_reason}", "{}"),
                )
                continue
            buy_tax = buy_cost(cost).total
            if cash < cost + buy_tax:
                continue
            cash -= (cost + buy_tax)
            open_mtm[s.ticker] = cost
            conn.execute(
                "INSERT INTO positions (ticker, qty, entry_price, entry_ts, "
                "stop_loss, atr_at_entry, days_held, high_water) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, ?)",
                (s.ticker, qty, s.price, datetime.now(timezone.utc),
                 s.stop_loss, s.atr, s.price),
            )
            conn.execute(
                "INSERT INTO events (ts, level, source, message, payload) "
                "VALUES (?, ?, ?, ?, ?)",
                (datetime.now(timezone.utc), "INFO", "paper_trader",
                 f"BUY {qty} {s.ticker} @ ₹{s.price:.2f} (SL ₹{s.stop_loss:.2f})",
                 json.dumps({"score": s.score, "triggers": list(s.triggers)})),
            )
            n_open += 1

    set_metadata("paper_cash", cash)
    await _update_equity_snapshot()


async def _update_equity_snapshot() -> None:
    """Append current equity to `equity_history`."""
    cash = float(get_metadata("paper_cash", default=0.0) or 0.0)
    async with with_async_connection() as conn:
        rows = conn.execute(
            "SELECT ticker, qty, entry_price FROM positions").fetchall()
    invested = sum(qty * px for _, qty, px in rows)

    quotes = await yahoo.fetch_quotes_async([r[0] for r in rows]) if rows else {}
    mtm = sum(qty * quotes.get(t, px) for t, qty, px in rows)
    total = cash + mtm

    async with with_async_connection() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO equity_history (ts, cash, invested, total) "
            "VALUES (?, ?, ?, ?)",
            (datetime.now(timezone.utc), cash, invested, total),
        )
