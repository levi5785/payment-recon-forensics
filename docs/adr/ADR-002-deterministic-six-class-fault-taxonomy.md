# ADR-002: Deterministic Six-Class Fault Taxonomy and Idempotent Retry Filtering

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Traditional end-of-day SQL balance checks compute `SUM(gateway_net) - SUM(core_net)` per `(currency, rail)`. When two faults have equal magnitude and opposite signs (or when a beneficiary hash is swapped with an identical amount), the aggregate difference is `$0.00`. An ML anomaly detector was considered, but banking operations teams require deterministic, auditable root-cause attribution before posting manual journal adjustments.

## Decision

Classify every payment leg deterministically across six explicit fault classes (`offsetting_reversal_pair`, `cross_cutoff_leg_split`, `duplicate_retry_netting`, `fee_rounding_drift`, `orphan_gateway_leg`, and `silent_beneficiary_swap`), then run a paired net-zero cancellation matcher within each `(currency, rail)` bucket to flag legs whose aggregate impact cancels to `$0.00`.

## War Story: The `DUPLICATE_IGNORED` False-Positive Bug

During initial testing against hard benign gateway retries, `v_payment_leg_summary` counted all `gateway_events` rows per `payment_id` without excluding terminal idempotency acknowledgments (`DUPLICATE_IGNORED` and `HEARTBEAT_ACK`). That caused legitimate gateway retries to register `gw_active_events = 2` and inflate false positives across all 18 idempotent retry cases in the corpus.

**Fix:** Filtered `WHERE status NOT IN ('DUPLICATE_IGNORED', 'HEARTBEAT_ACK')` directly inside `sql/03_leg_forensics_views.sql` and pinned the exact failure mode in `tests/test_sql_runner_and_regression.py::test_regression_duplicate_ignored_gateway_ack_does_not_trigger_false_positive`.

## Consequences

- **Positive:** Achieves 58/58 (100.0%) exact fault-class attribution on detected faults with 0 false positives across 1,140 clean transactions (including 42 hard benign edge cases).
- **Negative:** Sub-threshold 1-cent fee rounding drifts (2 of 60 injected faults) intentionally escape under the 2-cent default policy to avoid 10 false positives on benign FX display rounding.
