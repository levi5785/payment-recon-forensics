"""Rich diagnostic CLI formatting and JSON serialization for reconciliation reports.

Prints side-by-side baseline vs. forensics comparison tables so a reviewer can
read the aggregate blind spot, fault attribution breakdown, and prevalence
resolution-floor verdict in five seconds.
"""

from __future__ import annotations

import json

from payment_recon_forensics.models import AuditReport, FaultClass
from payment_recon_forensics.prevalence import PrevalencePoint


def _fmt_money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}${abs(cents) / 100:,.2f}"


def format_audit_report(
    report: AuditReport,
    prevalence_points: tuple[PrevalencePoint, ...] = (),
) -> str:
    """Render a compact, readable comparison table for terminal output."""
    recall = (
        report.true_positive_count / report.true_fault_count
        if report.true_fault_count
        else 1.0
    )
    exact_attr = (
        report.exact_class_matches / report.true_positive_count
        if report.true_positive_count
        else 1.0
    )
    nz_escape_pct = (
        (report.net_zero_true_faults / report.true_fault_count) * 100.0
        if report.true_fault_count
        else 0.0
    )

    lines = [
        f"PAYMENT RECONCILIATION FORENSICS :: {report.fixture_name}",
        "=" * 78,
        (
            f"Batch: {report.total_payments:,} payments | "
            f"Volume: {_fmt_money(report.total_volume_cents)} | "
            f"Injected faults: {report.true_fault_count}"
        ),
        "",
        "BASELINE VS. FORENSICS COMPARISON",
        "-" * 78,
        f"{'Check Method':<34} {'Detected':>10} {'Missed':>10} {'False Pos':>10} {'Verdict':>10}",
        "-" * 78,
        (
            f"{'End-of-Day Aggregate SQL':<34} "
            f"{f'{report.baseline_flagged_buckets} bkts':>10} "
            f"{f'{report.net_zero_true_faults} legs':>10} "
            f"{'0':>10} "
            f"{'BLIND':>10}"
        ),
        (
            f"{'Leg-Level Forensics Engine':<34} "
            f"{report.true_positive_count:>10} "
            f"{report.false_negative_count:>10} "
            f"{report.false_positive_count:>10} "
            f"{f'{recall * 100:.1f}%':>10}"
        ),
        "-" * 78,
        (
            f"Net-zero masked faults (aggregate diff = $0.00): "
            f"{report.net_zero_true_faults}/{report.true_fault_count} "
            f"({nz_escape_pct:.1f}% invisible to EOD SQL)"
        ),
        (
            f"Exact fault-class attribution on detected faults: "
            f"{report.exact_class_matches}/{report.true_positive_count} "
            f"({exact_attr * 100:.1f}%)"
        ),
        "",
        "FAULT CLASS BREAKDOWN",
        "-" * 78,
        f"{'Fault Class':<30} {'Ground Truth':>14} {'Predicted':>12} {'Net-Zero Masked':>18}",
        "-" * 78,
    ]

    for fc in FaultClass:
        if fc == FaultClass.CLEAN:
            continue
        gt_val = report.ground_truth_counts.get(fc.value, 0)
        pred_val = report.class_counts.get(fc.value, 0)
        masked_cnt = sum(
            1
            for item in report.findings
            if item.predicted_fault == fc and item.net_zero_masked
        )
        lines.append(f"{fc.value:<30} {gt_val:>14} {pred_val:>12} {masked_cnt:>18}")

    if prevalence_points:
        lines.extend(
            [
                "",
                "PREVALENCE & RESOLUTION-FLOOR POSTURE (AUTO-BLOCK GATE >= 95% PPV)",
                "-" * 78,
                (
                    f"{'Prevalence':>10} {'Floor PPV':>12} {'Upper-FPR PPV':>15} "
                    f"{'Auto-Block':>12} {'Clean N Needed':>16}"
                ),
                "-" * 78,
            ]
        )
        for pt in prevalence_points:
            status = "SUPPORTED" if pt.auto_block_supported else "UNSUPPORTED"
            lines.append(
                f"{pt.prevalence * 100:>9.2f}% "
                f"{pt.ppv_at_resolution_floor * 100:>11.1f}% "
                f"{pt.ppv_at_upper_bound * 100:>14.1f}% "
                f"{status:>12} "
                f"{pt.required_clean_samples_for_auto_block:>16,}"
            )

    return "\n".join(lines)


def audit_report_to_dict(
    report: AuditReport,
    prevalence_points: tuple[PrevalencePoint, ...] = (),
) -> dict:
    """Serialize an AuditReport and prevalence posture to a plain JSON dict."""
    return {
        "fixture_name": report.fixture_name,
        "total_payments": report.total_payments,
        "total_volume_cents": report.total_volume_cents,
        "baseline_flagged_buckets": report.baseline_flagged_buckets,
        "baseline_abs_diff_cents": report.baseline_abs_diff_cents,
        "true_fault_count": report.true_fault_count,
        "detected_fault_count": report.detected_fault_count,
        "true_positive_count": report.true_positive_count,
        "false_positive_count": report.false_positive_count,
        "false_negative_count": report.false_negative_count,
        "clean_count": report.clean_count,
        "net_zero_true_faults": report.net_zero_true_faults,
        "net_zero_detected_faults": report.net_zero_detected_faults,
        "exact_class_matches": report.exact_class_matches,
        "class_counts": report.class_counts,
        "ground_truth_counts": report.ground_truth_counts,
        "prevalence_posture": [
            {
                "prevalence": pt.prevalence,
                "resolution_floor_fpr": round(pt.resolution_floor_fpr, 6),
                "rule_of_three_upper_fpr": round(pt.rule_of_three_upper_fpr, 6),
                "ppv_at_resolution_floor": round(pt.ppv_at_resolution_floor, 6),
                "ppv_at_upper_bound": round(pt.ppv_at_upper_bound, 6),
                "auto_block_supported": pt.auto_block_supported,
                "required_clean_samples_for_auto_block": (
                    pt.required_clean_samples_for_auto_block
                ),
            }
            for pt in prevalence_points
        ],
    }


def format_audit_json(
    report: AuditReport,
    prevalence_points: tuple[PrevalencePoint, ...] = (),
) -> str:
    """Return pretty-printed JSON for programmatic CLI consumption."""
    return json.dumps(audit_report_to_dict(report, prevalence_points), indent=2)
