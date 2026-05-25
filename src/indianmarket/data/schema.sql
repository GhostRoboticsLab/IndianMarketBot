-- IndianMarketBot DuckDB schema.
-- Bootstrap idempotently via data.store.init_schema().

CREATE SEQUENCE IF NOT EXISTS seq_signals START 1;
CREATE SEQUENCE IF NOT EXISTS seq_trades START 1;

-- OHLCV cache, TTL via fetched_at
CREATE TABLE IF NOT EXISTS prices (
    ticker      VARCHAR NOT NULL,
    ts          TIMESTAMP NOT NULL,
    open        DOUBLE,
    high        DOUBLE,
    low         DOUBLE,
    close       DOUBLE,
    volume      BIGINT,
    dividend    DOUBLE DEFAULT 0,
    source      VARCHAR DEFAULT 'yahoo',
    fetched_at  TIMESTAMP NOT NULL,
    PRIMARY KEY (ticker, ts)
);
CREATE INDEX IF NOT EXISTS idx_prices_ticker_fetched ON prices(ticker, fetched_at);

-- Every signal ever emitted (immutable log)
CREATE TABLE IF NOT EXISTS signals (
    id              BIGINT PRIMARY KEY DEFAULT nextval('seq_signals'),
    ts              TIMESTAMP NOT NULL,
    bot             VARCHAR NOT NULL,         -- 'fire' | 'dividend' | 'swing' | 'paper'
    ticker          VARCHAR,
    action          VARCHAR NOT NULL,         -- 'BUY' | 'SELL' | 'HOLD' | 'ALERT'
    score           DOUBLE,
    price           DOUBLE,
    stop_loss       DOUBLE,
    target          DOUBLE,
    qty_suggested   INTEGER,
    rationale       VARCHAR,
    payload         JSON
);
CREATE INDEX IF NOT EXISTS idx_signals_bot_ts ON signals(bot, ts DESC);

-- Open paper-trader positions (single row per ticker)
CREATE TABLE IF NOT EXISTS positions (
    ticker          VARCHAR PRIMARY KEY,
    qty             INTEGER NOT NULL,
    entry_price     DOUBLE NOT NULL,
    entry_ts        TIMESTAMP NOT NULL,
    stop_loss       DOUBLE NOT NULL,
    atr_at_entry    DOUBLE NOT NULL,          -- NOT NULL fixes legacy bug #6
    days_held       INTEGER NOT NULL DEFAULT 0,
    high_water      DOUBLE,                   -- supports new trailing-stop fix (bug #5)
    meta            JSON
);

-- Closed trade history
CREATE TABLE IF NOT EXISTS trades (
    id              BIGINT PRIMARY KEY DEFAULT nextval('seq_trades'),
    ticker          VARCHAR NOT NULL,
    entry_ts        TIMESTAMP NOT NULL,
    exit_ts         TIMESTAMP NOT NULL,
    qty             INTEGER,
    entry_price     DOUBLE,
    exit_price      DOUBLE,
    net_pnl         DOUBLE,
    pnl_pct         DOUBLE,
    reason          VARCHAR
);

-- Equity curve, one row per tick (or per day depending on cadence)
CREATE TABLE IF NOT EXISTS equity_history (
    ts              TIMESTAMP PRIMARY KEY,
    cash            DOUBLE NOT NULL,
    invested        DOUBLE NOT NULL,
    total           DOUBLE NOT NULL
);

-- Structured event/log stream
CREATE TABLE IF NOT EXISTS events (
    ts              TIMESTAMP NOT NULL,
    level           VARCHAR NOT NULL,          -- 'INFO' | 'WARN' | 'ERROR' | 'THOUGHT'
    source          VARCHAR NOT NULL,          -- job name
    message         VARCHAR NOT NULL,
    payload         JSON
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts DESC);
CREATE INDEX IF NOT EXISTS idx_events_level_ts ON events(level, ts DESC);

-- Config snapshot for reproducibility + last-known regime cache
CREATE TABLE IF NOT EXISTS metadata (
    key             VARCHAR PRIMARY KEY,
    value           JSON,
    updated_at      TIMESTAMP NOT NULL
);
