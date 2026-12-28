"""Metrics collector producing docs/metrics.json from tests and experiments.

Reads machine-generated coverage.json and docs/experiments/*.json so no
published figure is typed by hand. Supports --skip-tests for CI and Makefile
pipelines where tests run as an earlier step.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = ROOT / "docs" / "experiments"
OUT_PATH = ROOT / "docs" / "metrics.json"


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Required input artifact not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect verified repository metrics.")
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="Read existing coverage.json instead of invoking tools/run_tests.py.",
    )
    args = parser.parse_args(argv)

    if not args.skip_tests:
        subprocess.run([sys.executable, str(ROOT / "tools" / "run_tests.py")], check=True)

    cov = _load_json(ROOT / "coverage.json")
    exp1 = _load_json(EXP_DIR / "exp1_aggregate_blind_spot.json")
    exp2 = _load_json(EXP_DIR / "exp2_fault_attribution_matrix.json")
    exp3 = _load_json(EXP_DIR / "exp3_prevalence_precision_curve.json")
    exp4 = _load_json(EXP_DIR / "exp4_cutoff_window_sensitivity.json")

    metrics = {
        "tests_total": cov["tests_total"],
        "coverage_line_pct": cov["coverage_line_pct"],
        "total_payments": exp1["total_payments"],
        "injected_faults": exp1["injected_faults"],
        "clean_payments": exp1["clean_payments"],
        "baseline_flagged_buckets": exp1["baseline_flagged_buckets"],
        "net_zero_masked_faults": exp1["net_zero_masked_faults"],
        "net_zero_escape_pct": exp1["net_zero_escape_pct"],
        "forensics_detected_faults": exp1["forensics_detected_faults"],
        "forensics_missed_faults": exp1["forensics_missed_faults"],
        "forensics_false_positives": exp1["forensics_false_positives"],
        "forensics_recall_pct": exp1["forensics_recall_pct"],
        "forensics_exact_attribution_pct": exp1["forensics_exact_attribution_pct"],
        "strict_1c_false_positives": exp2["fee_threshold_tradeoff"]["strict_1c_false_positives"],
        "resolution_floor_pct": exp3["resolution_floor_pct"],
        "rule_of_three_upper_fpr_pct": exp3["rule_of_three_upper_fpr_pct"],
        "unsupported_prevalence_tiers": exp3["unsupported_prevalence_tiers"],
        "ppv_at_0_10_pct_prevalence": exp3["ppv_at_0_10_pct_prevalence"],
        "required_clean_samples_at_0_10_pct": exp3["required_clean_samples_at_0_10_pct"],
        "tight_5m_false_positives": exp4["tight_5m_false_positives"],
        "loose_45m_cross_cutoff_caught": exp4["loose_45m_cross_cutoff_caught"],
    }

    anchors = {
        "tests_total": ["{} tests"],
        "coverage_line_pct": ["{}% line coverage"],
        "total_payments": ["{:,} payments", "{} payments"],
        "injected_faults": ["{} injected faults", "of {} faults"],
        "clean_payments": ["{:,} clean payments", "{} clean payments"],
        "baseline_flagged_buckets": ["flags only {} buckets", "{} buckets"],
        "net_zero_masked_faults": ["{} of 60", "{}/60"],
        "net_zero_escape_pct": ["{}% invisible", "({}%)"],
        "forensics_detected_faults": ["{} of 60 faults", "{}/60"],
        "forensics_missed_faults": ["misses {} sub-threshold", "{} false negatives"],
        "forensics_false_positives": ["{} false positives"],
        "forensics_recall_pct": ["{}% recall"],
        "forensics_exact_attribution_pct": ["{}% exact"],
        "strict_1c_false_positives": ["adds {} false positives", "{} false positives on benign"],
        "resolution_floor_pct": ["{}% resolution floor"],
        "rule_of_three_upper_fpr_pct": ["{}% upper FPR"],
        "unsupported_prevalence_tiers": ["{} of 5 prevalence tiers", "{}/5 prevalence tiers"],
        "ppv_at_0_10_pct_prevalence": ["drops to {}%", "{}% worst-case precision"],
        "required_clean_samples_at_0_10_pct": ["{:,} clean transactions"],
        "tight_5m_false_positives": ["{} false positives on slow NEFT"],
        "loose_45m_cross_cutoff_caught": ["{}/12 cross-cutoff"],
    }

    payload = {
        "metrics": metrics,
        "anchors": anchors,
        "checked_documents": [
            "README.md",
            "CHANGELOG.md",
            "docs/adr/ADR-001-sqlite-core-over-live-rdbms.md",
            "docs/adr/ADR-002-deterministic-six-class-fault-taxonomy.md",
            "docs/adr/ADR-003-resolution-floor-and-prevalence-pricing.md",
            "docs/adr/ADR-004-sql-dialect-wire-adapter-contract.md",
            "docs/adr/ADR-005-measurement-boundary-and-unobserved-legs.md",
        ],
        "note": "Every value is produced by running the test suite and deterministic experiments.",
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(metrics)} verified metrics to {OUT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
