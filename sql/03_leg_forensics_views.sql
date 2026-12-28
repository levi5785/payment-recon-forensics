-- Per-payment leg forensics view joining channel authorization, gateway settlement,
-- and core banking ledger postings.
-- Excludes terminal DUPLICATE_IGNORED and HEARTBEAT_ACK acknowledgments so idempotent
-- gateway retries do not trigger false duplicate alerts.

DROP VIEW IF EXISTS v_payment_leg_summary;

CREATE VIEW v_payment_leg_summary AS
WITH gw_agg AS (
    SELECT
        payment_id,
        COUNT(*) AS gw_active_events,
        SUM(CASE WHEN direction = 'DEBIT' AND status = 'SETTLED' THEN 1 ELSE 0 END)
            AS gw_debit_count,
        SUM(CASE WHEN direction = 'REVERSAL' AND status = 'SETTLED' THEN 1 ELSE 0 END)
            AS gw_reversal_count,
        SUM(
            CASE
                WHEN direction = 'DEBIT' AND status = 'SETTLED' THEN amount_cents
                WHEN direction = 'REVERSAL' AND status = 'SETTLED' THEN -amount_cents
                ELSE 0
            END
        ) AS gw_net_cents,
        MAX(CASE WHEN status = 'SETTLED' THEN fee_cents ELSE 0 END) AS gw_fee_cents,
        MIN(business_date) AS gw_min_date,
        MAX(business_date) AS gw_max_date,
        MAX(timestamp_utc) AS gw_last_ts
    FROM gateway_events
    WHERE status NOT IN ('DUPLICATE_IGNORED', 'HEARTBEAT_ACK')
    GROUP BY payment_id
),
core_agg AS (
    SELECT
        payment_id,
        COUNT(*) AS core_active_entries,
        SUM(CASE WHEN entry_type = 'DEBIT' AND status = 'POSTED' THEN 1 ELSE 0 END)
            AS core_debit_count,
        SUM(CASE WHEN entry_type = 'REVERSAL' AND status = 'POSTED' THEN 1 ELSE 0 END)
            AS core_reversal_count,
        SUM(CASE WHEN status = 'POSTED' THEN signed_amount_cents ELSE 0 END) AS core_net_cents,
        MAX(CASE WHEN status = 'POSTED' THEN fee_cents ELSE 0 END) AS core_fee_cents,
        MIN(business_date) AS core_min_date,
        MAX(business_date) AS core_max_date,
        MAX(timestamp_utc) AS core_last_ts,
        MAX(beneficiary_hash) AS core_beneficiary_hash
    FROM core_ledger
    WHERE status = 'POSTED'
    GROUP BY payment_id
)
SELECT
    ch.payment_id,
    ch.customer_id,
    ch.beneficiary_hash AS channel_beneficiary_hash,
    COALESCE(ca.core_beneficiary_hash, '') AS core_beneficiary_hash,
    ch.rail,
    ch.currency,
    ch.amount_cents AS authorized_amount_cents,
    ch.fee_cents AS authorized_fee_cents,
    ch.business_date AS channel_business_date,
    ch.timestamp_utc AS channel_ts,
    ch.status AS channel_status,
    ch.ground_truth_fault,
    COALESCE(ga.gw_active_events, 0) AS gw_active_events,
    COALESCE(ga.gw_debit_count, 0) AS gw_debit_count,
    COALESCE(ga.gw_reversal_count, 0) AS gw_reversal_count,
    COALESCE(ga.gw_net_cents, 0) AS gw_net_cents,
    COALESCE(ga.gw_fee_cents, 0) AS gw_fee_cents,
    COALESCE(ga.gw_min_date, '') AS gw_min_date,
    COALESCE(ga.gw_max_date, '') AS gw_max_date,
    COALESCE(ga.gw_last_ts, '') AS gw_last_ts,
    COALESCE(ca.core_active_entries, 0) AS core_active_entries,
    COALESCE(ca.core_debit_count, 0) AS core_debit_count,
    COALESCE(ca.core_reversal_count, 0) AS core_reversal_count,
    COALESCE(ca.core_net_cents, 0) AS core_net_cents,
    COALESCE(ca.core_fee_cents, 0) AS core_fee_cents,
    COALESCE(ca.core_min_date, '') AS core_min_date,
    COALESCE(ca.core_max_date, '') AS core_max_date,
    COALESCE(ca.core_last_ts, '') AS core_last_ts
FROM channel_events ch
LEFT JOIN gw_agg ga ON ch.payment_id = ga.payment_id
LEFT JOIN core_agg ca ON ch.payment_id = ca.payment_id
ORDER BY ch.payment_id;
