-- Core banking three-layer payment reconciliation schema.
-- Designed for SQLite execution offline with ANSI SQL types portable to Oracle and SQL Server.

DROP TABLE IF EXISTS core_ledger;
DROP TABLE IF EXISTS gateway_events;
DROP TABLE IF EXISTS channel_events;

CREATE TABLE channel_events (
    payment_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    beneficiary_hash TEXT NOT NULL,
    rail TEXT NOT NULL CHECK (rail IN ('NEFT', 'RTGS', 'IMPS', 'WIRE')),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'AED', 'INR')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
    fee_cents INTEGER NOT NULL CHECK (fee_cents >= 0),
    business_date TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    status TEXT NOT NULL,
    ground_truth_fault TEXT NOT NULL DEFAULT 'clean'
);

CREATE TABLE gateway_events (
    event_id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL,
    rail TEXT NOT NULL CHECK (rail IN ('NEFT', 'RTGS', 'IMPS', 'WIRE')),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'AED', 'INR')),
    amount_cents INTEGER NOT NULL CHECK (amount_cents >= 0),
    fee_cents INTEGER NOT NULL CHECK (fee_cents >= 0),
    business_date TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT', 'REVERSAL')),
    status TEXT NOT NULL
);

CREATE TABLE core_ledger (
    entry_id TEXT PRIMARY KEY,
    payment_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    beneficiary_hash TEXT NOT NULL,
    rail TEXT NOT NULL CHECK (rail IN ('NEFT', 'RTGS', 'IMPS', 'WIRE')),
    currency TEXT NOT NULL CHECK (currency IN ('USD', 'AED', 'INR')),
    signed_amount_cents INTEGER NOT NULL,
    fee_cents INTEGER NOT NULL CHECK (fee_cents >= 0),
    business_date TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN ('DEBIT', 'CREDIT', 'REVERSAL')),
    status TEXT NOT NULL
);

CREATE INDEX idx_channel_date_rail ON channel_events(business_date, rail);
CREATE INDEX idx_gateway_payment ON gateway_events(payment_id, status);
CREATE INDEX idx_core_payment ON core_ledger(payment_id, entry_type);
