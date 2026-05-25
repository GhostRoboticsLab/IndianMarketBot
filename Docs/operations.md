# Operations Runbook

Day-2 operations for IndianMarketBot. If you're setting up a fresh box, read
[`pi_setup.md`](pi_setup.md) first.

---

## State layout

```
$IMBOT_HOME/                 (default: ~/.imbot)
├── state.duckdb             # all signals, positions, trades, equity, events
├── config.toml              # per-user overrides (optional)
└── yfinance.cache           # yfinance's own request cache (not ours)
```

For systemd installs, set `Environment=IMBOT_HOME=/var/lib/imbot` and ensure
the daemon user owns it.

---

## Daemon lifecycle

```bash
# start / stop / status / logs
sudo systemctl start imbot
sudo systemctl stop imbot
sudo systemctl status imbot
journalctl -u imbot -f                       # follow live
journalctl -u imbot --since "1 hour ago"     # recent

# Reload after editing /etc/systemd/system/imbot.service
sudo systemctl daemon-reload
sudo systemctl restart imbot
```

The daemon installs SIGTERM/SIGINT handlers and stops cleanly within ~5
seconds. systemd's `Restart=on-failure` brings it back up if it crashes.

---

## Health checks

Every 30 s the daemon writes an `INFO` row to `events` from `source='health'`.
If the most recent one is more than 2 minutes old, the daemon is wedged or
dead.

```bash
imbot db inspect | head -30
# Look for: source='health'  message='heartbeat'
```

For Pi-on-wall use, leave `imbot ui` running on a separate console; the
header bar shows `● LIVE` when the daemon is heartbeating recently and
`○ STALE` otherwise (planned — currently it shows NSE open/closed).

---

## Database upkeep

DuckDB is robust but events accumulate. The schema has no automatic GC.

```bash
# Manual cleanup — events older than 30 days
sqlite3 -- (no, DuckDB only)
duckdb ~/.imbot/state.duckdb "DELETE FROM events WHERE ts < now() - INTERVAL 30 DAY"

# Compact after big deletes
duckdb ~/.imbot/state.duckdb "CHECKPOINT"

# Backup
cp ~/.imbot/state.duckdb ~/.imbot/state.duckdb.$(date +%F).bak
```

A future job (out of scope for v1) will run `DELETE FROM events WHERE ts < now() - INTERVAL X DAY` nightly.

---

## Recovery scenarios

### "The daemon won't start"

```bash
journalctl -u imbot -n 50 --no-pager
```

Most common: yfinance is rate-limited or the DuckDB file is locked by a
lingering process.

```bash
# Find a stale process holding the file
fuser ~/.imbot/state.duckdb
# Kill it if it's not the current daemon
kill <pid>
```

### "I think paper_trader corrupted state"

Snapshot first, then inspect:

```bash
cp ~/.imbot/state.duckdb /tmp/imbot.bak
duckdb ~/.imbot/state.duckdb "SELECT * FROM positions; SELECT count(*) FROM trades;"
```

To reset the paper account without losing signal history:

```sql
DELETE FROM positions;
DELETE FROM equity_history;
DELETE FROM metadata WHERE key IN ('paper_cash', 'paper_last_days_increment');
```

To reset everything to zero:

```bash
rm ~/.imbot/state.duckdb
imbot db init
```

### "yfinance is returning garbage / nothing"

The daemon's `fetch_*_async` helpers already retry with backoff; transient
hiccups are invisible. If Yahoo is fundamentally broken (rare but happens):

1. Check `events WHERE level='WARN' AND source LIKE 'yahoo%'`.
2. Force a price refresh with fault injection to confirm the wrapper still
   works: `IMBOT_YAHOO_FAULT_INJECT=raise imbot fire` should fail gracefully
   on every ticker.
3. If you need to wait it out, stop the daemon (`systemctl stop imbot`) —
   the UI keeps working from cached prices.

### "Daemon ran 24/7 last weekend and made trades on stale data"

It shouldn't — `@requires_market_open` gates every decision job. But verify:

```sql
SELECT date_trunc('hour', ts) AS hour, count(*)
FROM events WHERE source LIKE '%paper%'
GROUP BY 1 ORDER BY 1 DESC LIMIT 20;
```

Hours should fall inside 09:15-15:30 IST Mon-Fri. If not, file an issue
with the `events` rows attached.

---

## Migrating from the legacy paper trader

The old `Src/paper_trader.py` (kept as `legacy/paper_trader.py` until C13;
removed thereafter) wrote `virtual_account_state.json`. If you still have
that file:

```bash
imbot db migrate-json legacy/virtual_account_state.json
imbot db inspect
```

Positions without an `atr` field in the JSON are skipped with a `WARN`
event (the new schema requires `atr_at_entry NOT NULL`).

---

## Observability cheatsheet

```sql
-- recent signals per bot
SELECT bot, count(*) FROM signals
WHERE ts > now() - INTERVAL 1 DAY GROUP BY 1;

-- equity curve last 30 days
SELECT date_trunc('day', ts) AS d, max(total) - min(total) AS swing
FROM equity_history WHERE ts > now() - INTERVAL 30 DAY GROUP BY 1 ORDER BY 1;

-- top winners / losers
SELECT ticker, pnl_pct, reason FROM trades ORDER BY pnl_pct DESC LIMIT 10;
SELECT ticker, pnl_pct, reason FROM trades ORDER BY pnl_pct ASC LIMIT 10;
```

For ad-hoc queries either use the `duckdb` CLI or `imbot db inspect` for a
summary view.

---

## Upgrading

```bash
cd ~/imbot
git pull
source venv/bin/activate
pip install -e .          # picks up any new deps
sudo systemctl restart imbot
imbot ui                  # check the dashboard still renders
```

Database migrations land in `src/indianmarket/data/schema.sql`; the schema
bootstrap is idempotent (`CREATE TABLE IF NOT EXISTS`). Destructive column
changes will arrive with explicit migration commands in the release notes —
read those before upgrading.
