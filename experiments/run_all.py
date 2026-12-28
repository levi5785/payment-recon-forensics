"""Deterministic four-experiment suite for payment-recon-forensics.

Runs all four experiments offline against the committed seed-42 fixture and
writes reproducible JSON receipts to docs/experiments/.
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from payment_recon_forensics.config import load_policy  # noqa: E402
from payment_recon_forensics.engine import run_forensics_audit  # noqa: E402
from payment_recon_forensics.models import FaultClass  # noqa: E402
from payment_recon_forensics.prevalence import evaluate_prevalence_curve  # noqa: E402
from payment_recon_forensics.sql_runner import load_fixture_json  # noqa: E402

FIXTURE_PATH = ROOT / "data" / "fixtures" / "payment_batch_seed42.json"
POLICY_PATH = ROOT / "config" / "recon_policy.json"
OUT_DIR = ROOT / "docs" / "experiments"


def _write_json(name: str, payload: dict) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    target = OUT_DIR / name
    target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return target


def main() -> int:
    fixture = load_fixture_json(FIXTURE_PATH)
    policy = load_policy(POLICY_PATH)
    report = run_forensics_audit(fixture, policy, fixture_name=FIXTURE_PATH.name)

    recall = report.true_positive_count / report.true_fault_count
    nz_escape_pct = round((report.net_zero_true_faults / report.true_fault_count) * 100.0, 1)
    recall_pct = round(recall * 100.0, 1)
    exact_attr_pct = round((report.exact_class_matches / report.true_positive_count) * 100.0, 1)

    # Experiment 1: Aggregate EOD SQL blind spot vs. leg-level forensics.
    exp1 = {
        "experiment": "exp1_aggregate_blind_spot",
        "fixture": FIXTURE_PATH.name,
        "total_payments": report.total_payments,
        "total_volume_dollars": round(report.total_volume_cents / 100.0, 2),
        "injected_faults": report.true_fault_count,
        "clean_payments": report.clean_count,
        "baseline_flagged_buckets": report.baseline_flagged_buckets,
        "baseline_total_buckets": len(report.baseline_rows),
        "baseline_abs_diff_dollars": round(report.baseline_abs_diff_cents / 100.0, 2),
        "net_zero_masked_faults": report.net_zero_true_faults,
        "net_zero_escape_pct": nz_escape_pct,
        "forensics_detected_faults": report.true_positive_count,
        "forensics_missed_faults": report.false_negative_count,
        "forensics_false_positives": report.false_positive_count,
        "forensics_recall_pct": recall_pct,
        "forensics_exact_attribution_pct": exact_attr_pct,
    }
    _write_json("exp1_aggregate_blind_spot.json", exp1)

    # Experiment 2: Six-class attribution matrix + fee-threshold trade-off.
    strict_fee_policy = replace(policy, fee_rounding_alert_cents=1)
    strict_report = run_forensics_audit(fixture, strict_fee_policy, fixture_name="strict_1c")
    class_rows = []
    for fc in FaultClass:
        if fc == FaultClass.CLEAN:
            continue
        gt_val = report.ground_truth_counts.get(fc.value, 0)
        pred_val = report.class_counts.get(fc.value, 0)
        masked_val = sum(
            1 for f in report.findings if f.predicted_fault == fc and f.net_zero_masked
        )
        class_rows.append(
            {
                "fault_class": fc.value,
                "ground_truth": gt_val,
                "predicted": pred_val,
                "net_zero_masked": masked_val,
                "missed": gt_val - pred_val,
            }
        )
    exp2 = {
        "experiment": "exp2_fault_attribution_matrix",
        "default_fee_alert_cents": policy.fee_rounding_alert_cents,
        "exact_class_matches": report.exact_class_matches,
        "detected_faults": report.true_positive_count,
        "classes": class_rows,
        "fee_threshold_tradeoff": {
            "policy_2c_detected": report.true_positive_count,
            "policy_2c_missed": report.false_negative_count,
            "policy_2c_false_positives": report.false_positive_count,
            "strict_1c_detected": strict_report.true_positive_count,
            "strict_1c_missed": strict_report.false_negative_count,
            "strict_1c_false_positives": strict_report.false_positive_count,
        },
    }
    _write_json("exp2_fault_attribution_matrix.json", exp2)

    # Experiment 3: Prevalence-adjusted precision and resolution floor.
    curve = evaluate_prevalence_curve(
        false_positives=report.false_positive_count,
        clean_count=report.clean_count,
        recall=recall,
        prevalence_grid=policy.prevalence_grid,
        min_precision=policy.auto_block_min_precision,
    )
    unsupported_tiers = sum(1 for pt in curve if not pt.auto_block_supported)
    tier_01 = next(pt for pt in curve if abs(pt.prevalence - 0.001) < 1e-9)
    exp3 = {
        "experiment": "exp3_prevalence_precision_curve",
        "clean_sample_size": report.clean_count,
        "observed_false_positives": report.false_positive_count,
        "resolution_floor_pct": round((1.0 / report.clean_count) * 100.0, 3),
        "rule_of_three_upper_fpr_pct": round((3.0 / report.clean_count) * 100.0, 3),
        "auto_block_min_precision_pct": round(policy.auto_block_min_precision * 100.0, 1),
        "unsupported_prevalence_tiers": unsupported_tiers,
        "total_prevalence_tiers": len(curve),
        "ppv_at_0_10_pct_prevalence": round(tier_01.ppv_at_upper_bound * 100.0, 1),
        "required_clean_samples_at_0_10_pct": tier_01.required_clean_samples_for_auto_block,
        "curve": [
            {
                "prevalence_pct": round(pt.prevalence * 100.0, 2),
                "ppv_at_resolution_floor_pct": round(pt.ppv_at_resolution_floor * 100.0, 1),
                "ppv_at_upper_bound_pct": round(pt.ppv_at_upper_bound * 100.0, 1),
                "auto_block_supported": pt.auto_block_supported,
                "required_clean_samples": pt.required_clean_samples_for_auto_block,
            }
            for pt in curve
        ],
    }
    _write_json("exp3_prevalence_precision_curve.json", exp3)

    # Experiment 4: Cutoff grace-window sensitivity sweep.
    sweep_rows = []
    for grace_min in (5, 10, 15, 25, 45):
        pol = replace(policy, cutoff_grace_minutes=grace_min)
        rep = run_forensics_audit(fixture, pol, fixture_name=f"grace_{grace_min}m")
        cc_caught = sum(
            1
            for f in rep.findings
            if f.ground_truth_fault == FaultClass.CROSS_CUTOFF_LEG_SPLIT.value
            and f.predicted_fault == FaultClass.CROSS_CUTOFF_LEG_SPLIT
        )
        sweep_rows.append(
            {
                "cutoff_grace_minutes": grace_min,
                "cross_cutoff_caught": cc_caught,
                "cross_cutoff_total": 12,
                "false_positives": rep.false_positive_count,
                "false_negatives": rep.false_negative_count,
            }
        )
    exp4 = {
        "experiment": "exp4_cutoff_window_sensitivity",
        "default_grace_minutes": policy.cutoff_grace_minutes,
        "tight_5m_false_positives": sweep_rows[0]["false_positives"],
        "loose_45m_cross_cutoff_caught": sweep_rows[-1]["cross_cutoff_caught"],
        "sweep": sweep_rows,
    }
    _write_json("exp4_cutoff_window_sensitivity.json", exp4)

    print("Experiments complete:")
    print(f"  Exp 1: {exp1['net_zero_masked_faults']}/{exp1['injected_faults']} "
          f"({exp1['net_zero_escape_pct']}%) net-zero masked; forensics caught "
          f"{exp1['forensics_detected_faults']}/{exp1['injected_faults']} "
          f"({exp1['forensics_recall_pct']}%)")
    print(f"  Exp 2: {exp2['exact_class_matches']}/{exp2['detected_faults']} exact attribution; "
          f"1c threshold adds {exp2['fee_threshold_tradeoff']['strict_1c_false_positives']} FP")
    print(f"  Exp 3: {exp3['unsupported_prevalence_tiers']}/{exp3['total_prevalence_tiers']} "
          f"tiers unsupported for auto-block; 0.10% prevalence PPV="
          f"{exp3['ppv_at_0_10_pct_prevalence']}% "
          f"(needs {exp3['required_clean_samples_at_0_10_pct']:,} clean samples)")
    print(f"  Exp 4: 5m grace -> {exp4['tight_5m_false_positives']} FP; "
          f"45m grace -> {exp4['loose_45m_cross_cutoff_caught']}/12 cross-cutoff caught")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
