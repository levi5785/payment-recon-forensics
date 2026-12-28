-- Traditional end-of-day aggregate SQL balance check (baseline).
-- Aggregates settled gateway volume vs. net posted core ledger volume per currency and rail.
-- Structurally blind to offsetting reversals, cross-cutoff splits, duplicate netting,
-- and beneficiary swaps whose net sum cancels to zero.

DROP VIEW IF EXISTS v_aggregate_eod_baseline;

CREATE VIEW v_aggregate_eod_baseline AS
WITH gateway_totals AS (
    SELECT
        currency,
        rail,
        SUM(
            CASE
                WHEN direction = 'DEBIT' AND status = 'SETTLED' THEN amount_cents
                WHEN direction = 'REVERSAL' AND status = 'SETTLED' THEN -amount_cents
                ELSE 0
            END
        ) AS gateway_net_cents,
        COUNT(DISTINCT CASE WHEN status = 'SETTLED' THEN payment_id END) AS gateway_settled_count
    FROM gateway_events
    GROUP BY currency, rail
),
core_totals AS (
    SELECT
        currency,
        rail,
        SUM(
            CASE
                WHEN status = 'POSTED' THEN signed_amount_cents
                ELSE 0
            END
        ) AS core_net_cents,
        COUNT(DISTINCT CASE WHEN status = 'POSTED' THEN payment_id END) AS core_posted_count
    FROM core_ledger
    GROUP BY currency, rail
)
SELECT
    COALESCE(g.currency, c.currency) AS currency,
    COALESCE(g.rail, c.rail) AS rail,
    COALESCE(g.gateway_net_cents, 0) AS gateway_net_cents,
    COALESCE(c.core_net_cents, 0) AS core_net_cents,
    (COALESCE(g.gateway_net_cents, 0) - COALESCE(c.core_net_cents, 0)) AS net_diff_cents,
    COALESCE(g.gateway_settled_count, 0) AS gateway_settled_count,
    COALESCE(c.core_posted_count, 0) AS core_posted_count
FROM gateway_totals g
LEFT JOIN core_totals c
    ON g.currency = c.currency AND g.rail = c.rail;
