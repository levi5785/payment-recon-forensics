"""Deterministic six-class payment reconciliation forensics engine.

Runs both the traditional aggregate end-of-day SQL balance check (baseline)
and per-payment leg forensics over the same SQLite database, then detects
paired net-zero cancellations that aggregate SQL cannot observe.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from payment_recon_forensics.config import ReconPolicy
from payment_recon_forensics.models import (
    NET_ZERO_FAULT_CLASSES,
    AuditReport,
    FaultClass,
    FaultFinding,
    PaymentLegRecord,
)
from payment_recon_forensics.sql_runner import (
    build_sqlite_database,
    query_aggregate_baseline,
    query_payment_legs,
)


def _parse_utc(ts: str) -> datetime | None:
    if not ts:
        return None
    normalized = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)
    return dt.astimezone(timezone.utc)


def _lag_minutes(ts_a: str, ts_b: str) -> float:
    dt_a = _parse_utc(ts_a)
    dt_b = _parse_utc(ts_b)
    if dt_a is None or dt_b is None:
        return 0.0
    return abs((dt_b - dt_a).total_seconds()) / 60.0


def classify_payment_legs(
    legs: tuple[PaymentLegRecord, ...],
    policy: ReconPolicy,
) -> tuple[FaultFinding, ...]:
    """Classify every payment leg and link paired net-zero cancellations."""
    preliminary: dict[str, tuple[FaultClass, int, int, bool, str]] = {}
    reversal_imbalances: dict[tuple[str, str], list[PaymentLegRecord]] = defaultdict(list)
    dup_candidates: dict[tuple[str, str], list[PaymentLegRecord]] = defaultdict(list)
    orphan_candidates: dict[tuple[str, str], list[PaymentLegRecord]] = defaultdict(list)

    for leg in legs:
        leg_diff = leg.gw_net_cents - leg.core_net_cents
        fee_diff = leg.gw_fee_cents - leg.core_fee_cents
        bucket = (leg.currency, leg.rail)

        if (
            leg.core_active_entries > 0
            and leg.core_beneficiary_hash
            and leg.core_beneficiary_hash != leg.channel_beneficiary_hash
        ):
            preliminary[leg.payment_id] = (
                FaultClass.SILENT_BENEFICIARY_SWAP,
                leg_diff,
                fee_diff,
                True,
                (
                    f"Core beneficiary {leg.core_beneficiary_hash[:8]} differs from "
                    f"authorized {leg.channel_beneficiary_hash[:8]}"
                ),
            )
            continue

        if leg.gw_reversal_count != leg.core_reversal_count and leg_diff != 0:
            reversal_imbalances[bucket].append(leg)
            continue

        if (leg.gw_debit_count > 1 or leg.core_debit_count > 1) and leg_diff != 0:
            dup_candidates[bucket].append(leg)
            continue

        if leg.gw_debit_count >= 1 and leg.core_active_entries == 0:
            orphan_candidates[bucket].append(leg)
            continue

        if (
            leg.gw_max_date
            and leg.core_max_date
            and leg.gw_max_date != leg.core_max_date
        ):
            lag = _lag_minutes(leg.gw_last_ts, leg.core_last_ts)
            if lag > policy.cutoff_grace_minutes:
                preliminary[leg.payment_id] = (
                    FaultClass.CROSS_CUTOFF_LEG_SPLIT,
                    leg_diff,
                    fee_diff,
                    True,
                    (
                        f"Gateway date {leg.gw_max_date} vs core date {leg.core_max_date} "
                        f"(lag {lag:.1f}m > grace {policy.cutoff_grace_minutes}m)"
                    ),
                )
                continue

        if abs(fee_diff) >= policy.fee_rounding_alert_cents:
            preliminary[leg.payment_id] = (
                FaultClass.FEE_ROUNDING_DRIFT,
                leg_diff,
                fee_diff,
                False,
                (
                    f"Fee diff {fee_diff:+d}c exceeds alert threshold "
                    f"{policy.fee_rounding_alert_cents}c"
                ),
            )
            continue

        preliminary[leg.payment_id] = (
            FaultClass.CLEAN,
            leg_diff,
            fee_diff,
            False,
            "All three payment layers match within policy bounds",
        )

    # Pair offsetting reversals within the same (currency, rail) bucket.
    for bucket, bucket_legs in reversal_imbalances.items():
        used: set[str] = set()
        for idx, leg_a in enumerate(bucket_legs):
            if leg_a.payment_id in used:
                continue
            diff_a = leg_a.gw_net_cents - leg_a.core_net_cents
            partner = None
            for leg_b in bucket_legs[idx + 1 :]:
                if leg_b.payment_id in used:
                    continue
                diff_b = leg_b.gw_net_cents - leg_b.core_net_cents
                if diff_a + diff_b == 0:
                    partner = leg_b
                    break
            if partner is not None:
                used.add(leg_a.payment_id)
                used.add(partner.payment_id)
                reason = (
                    f"Offsetting reversal pair with {partner.payment_id} in "
                    f"{bucket[0]}/{bucket[1]} cancels to $0.00"
                )
                preliminary[leg_a.payment_id] = (
                    FaultClass.OFFSETTING_REVERSAL_PAIR,
                    diff_a,
                    leg_a.gw_fee_cents - leg_a.core_fee_cents,
                    True,
                    reason,
                )
                preliminary[partner.payment_id] = (
                    FaultClass.OFFSETTING_REVERSAL_PAIR,
                    partner.gw_net_cents - partner.core_net_cents,
                    partner.gw_fee_cents - partner.core_fee_cents,
                    True,
                    (
                        f"Offsetting reversal pair with {leg_a.payment_id} in "
                        f"{bucket[0]}/{bucket[1]} cancels to $0.00"
                    ),
                )
            else:
                preliminary[leg_a.payment_id] = (
                    FaultClass.OFFSETTING_REVERSAL_PAIR,
                    diff_a,
                    leg_a.gw_fee_cents - leg_a.core_fee_cents,
                    False,
                    f"Unpaired reversal imbalance of {diff_a:+d}c",
                )

    # Pair duplicate retry debits with equal-magnitude unposted core legs.
    for bucket in set(dup_candidates.keys()) | set(orphan_candidates.keys()):
        dups = dup_candidates.get(bucket, [])
        orphans = orphan_candidates.get(bucket, [])
        used_orphans: set[str] = set()
        for dup_leg in dups:
            diff_d = dup_leg.gw_net_cents - dup_leg.core_net_cents
            matched_orphan = None
            for orph in orphans:
                if orph.payment_id in used_orphans:
                    continue
                diff_o = orph.gw_net_cents - orph.core_net_cents
                if diff_d + diff_o == 0:
                    matched_orphan = orph
                    break
            if matched_orphan is not None:
                used_orphans.add(matched_orphan.payment_id)
                preliminary[dup_leg.payment_id] = (
                    FaultClass.DUPLICATE_RETRY_NETTING,
                    diff_d,
                    dup_leg.gw_fee_cents - dup_leg.core_fee_cents,
                    True,
                    (
                        f"Duplicate retry debit netted by unposted leg "
                        f"{matched_orphan.payment_id}"
                    ),
                )
                preliminary[matched_orphan.payment_id] = (
                    FaultClass.DUPLICATE_RETRY_NETTING,
                    matched_orphan.gw_net_cents - matched_orphan.core_net_cents,
                    matched_orphan.gw_fee_cents - matched_orphan.core_fee_cents,
                    True,
                    f"Unposted core leg netted by duplicate retry {dup_leg.payment_id}",
                )
            else:
                preliminary[dup_leg.payment_id] = (
                    FaultClass.DUPLICATE_RETRY_NETTING,
                    diff_d,
                    dup_leg.gw_fee_cents - dup_leg.core_fee_cents,
                    False,
                    f"Unpaired duplicate debit of {diff_d:+d}c",
                )

        for orph in orphans:
            if orph.payment_id not in used_orphans:
                diff_o = orph.gw_net_cents - orph.core_net_cents
                preliminary[orph.payment_id] = (
                    FaultClass.ORPHAN_GATEWAY_LEG,
                    diff_o,
                    orph.gw_fee_cents - orph.core_fee_cents,
                    False,
                    "Gateway settled leg has no matching core ledger posting",
                )

    findings: list[FaultFinding] = []
    for leg in legs:
        pred, leg_diff, fee_diff, masked, reason = preliminary[leg.payment_id]
        findings.append(
            FaultFinding(
                payment_id=leg.payment_id,
                customer_id=leg.customer_id,
                rail=leg.rail,
                currency=leg.currency,
                predicted_fault=pred,
                ground_truth_fault=leg.ground_truth_fault,
                amount_cents=leg.authorized_amount_cents,
                leg_diff_cents=leg_diff,
                fee_diff_cents=fee_diff,
                net_zero_masked=masked,
                reason=reason,
            )
        )
    return tuple(findings)


def run_forensics_audit(
    fixture: dict,
    policy: ReconPolicy,
    fixture_name: str = "in-memory-fixture",
) -> AuditReport:
    """Execute SQL baseline + per-leg forensics and return an AuditReport."""
    conn = build_sqlite_database(fixture)
    try:
        baseline_rows = query_aggregate_baseline(conn)
        legs = query_payment_legs(conn)
    finally:
        conn.close()

    findings = classify_payment_legs(legs, policy)

    baseline_flagged = sum(
        1 for row in baseline_rows if abs(row.net_diff_cents) > policy.aggregate_tolerance_cents
    )
    baseline_abs_diff = sum(abs(row.net_diff_cents) for row in baseline_rows)
    total_volume = sum(leg.authorized_amount_cents for leg in legs)

    class_counts: dict[str, int] = {fc.value: 0 for fc in FaultClass}
    gt_counts: dict[str, int] = {fc.value: 0 for fc in FaultClass}

    true_faults = 0
    detected_faults = 0
    tp = 0
    fp = 0
    fn = 0
    clean_total = 0
    nz_true = 0
    nz_detected = 0
    exact_matches = 0

    for item in findings:
        class_counts[item.predicted_fault.value] += 1
        gt_counts[item.ground_truth_fault] = gt_counts.get(item.ground_truth_fault, 0) + 1
        is_gt_fault = item.ground_truth_fault != FaultClass.CLEAN.value
        is_pred_fault = item.predicted_fault != FaultClass.CLEAN

        if is_gt_fault:
            true_faults += 1
            if FaultClass(item.ground_truth_fault) in NET_ZERO_FAULT_CLASSES:
                nz_true += 1
                if is_pred_fault:
                    nz_detected += 1
        else:
            clean_total += 1

        if is_pred_fault:
            detected_faults += 1
        if is_gt_fault and is_pred_fault:
            tp += 1
            if item.predicted_fault.value == item.ground_truth_fault:
                exact_matches += 1
        elif not is_gt_fault and is_pred_fault:
            fp += 1
        elif is_gt_fault and not is_pred_fault:
            fn += 1

    return AuditReport(
        fixture_name=fixture_name,
        total_payments=len(legs),
        total_volume_cents=total_volume,
        baseline_rows=baseline_rows,
        baseline_flagged_buckets=baseline_flagged,
        baseline_abs_diff_cents=baseline_abs_diff,
        findings=findings,
        true_fault_count=true_faults,
        detected_fault_count=detected_faults,
        true_positive_count=tp,
        false_positive_count=fp,
        false_negative_count=fn,
        clean_count=clean_total,
        net_zero_true_faults=nz_true,
        net_zero_detected_faults=nz_detected,
        exact_class_matches=exact_matches,
        class_counts=class_counts,
        ground_truth_counts=gt_counts,
    )
