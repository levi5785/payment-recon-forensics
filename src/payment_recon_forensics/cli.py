"""Command-line interface for payment-recon-forensics.

Exit codes:
  0: Audit completed with zero detected faults (or utility command succeeded).
  2: Audit completed cleanly and detected reconciliation faults (tool answered no).
  1: Input validation, policy, fixture, or runtime error (tool failed to answer).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from payment_recon_forensics.config import PolicyError, load_policy
from payment_recon_forensics.dialect_adapter import DialectError, translate_sql_for_dialect
from payment_recon_forensics.engine import run_forensics_audit
from payment_recon_forensics.fixture_generator import write_fixture
from payment_recon_forensics.prevalence import evaluate_prevalence_curve
from payment_recon_forensics.reporting import format_audit_json, format_audit_report
from payment_recon_forensics.sql_runner import FixtureError, load_fixture_json


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="recon-forensics",
        description="Deterministic multi-rail payment reconciliation forensics CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    audit_p = sub.add_parser("audit", help="Run baseline vs. leg-level forensics audit.")
    audit_p.add_argument("--fixture", required=True, help="Path to payment batch JSON fixture.")
    audit_p.add_argument(
        "--policy",
        default="config/recon_policy.json",
        help="Path to reconciliation policy JSON.",
    )
    audit_p.add_argument(
        "--format",
        choices=("table", "json"),
        default="table",
        help="Output format (table or json).",
    )
    audit_p.add_argument(
        "--allow-faults",
        action="store_true",
        help="Return exit code 0 even when reconciliation faults are found.",
    )

    gen_p = sub.add_parser("generate-fixture", help="Generate a deterministic batch fixture.")
    gen_p.add_argument("--output", required=True, help="Destination JSON file path.")
    gen_p.add_argument("--seed", type=int, default=42, help="Random seed.")
    gen_p.add_argument("--count", type=int, default=1200, help="Total payments to generate.")

    trans_p = sub.add_parser(
        "translate-sql",
        help="Translate ANSI SQL reconciliation views to Oracle or SQL Server syntax.",
    )
    trans_p.add_argument("--sql-file", required=True, help="Source ANSI SQL file.")
    trans_p.add_argument(
        "--dialect",
        choices=("sqlite", "oracle", "sqlserver"),
        required=True,
        help="Target SQL dialect.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry point returning explicit process exit codes."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "audit":
            policy = load_policy(args.policy)
            fixture = load_fixture_json(args.fixture)
            report = run_forensics_audit(
                fixture=fixture,
                policy=policy,
                fixture_name=Path(args.fixture).name,
            )
            recall = (
                report.true_positive_count / report.true_fault_count
                if report.true_fault_count
                else 1.0
            )
            prevalence_points = evaluate_prevalence_curve(
                false_positives=report.false_positive_count,
                clean_count=report.clean_count,
                recall=recall,
                prevalence_grid=policy.prevalence_grid,
                min_precision=policy.auto_block_min_precision,
            )
            if args.format == "json":
                print(format_audit_json(report, prevalence_points))
            else:
                print(format_audit_report(report, prevalence_points))
            if report.detected_fault_count > 0 and not args.allow_faults:
                return 2
            return 0

        if args.command == "generate-fixture":
            fixture = write_fixture(args.output, seed=args.seed, total_payments=args.count)
            meta = fixture["metadata"]
            print(
                f"Wrote {meta['total_payments']} payments (seed={meta['seed']}, "
                f"faults={meta['injected_faults']}) to {args.output}"
            )
            return 0

        if args.command == "translate-sql":
            src_path = Path(args.sql_file)
            if not src_path.is_file():
                raise FixtureError(f"SQL file not found: {src_path}")
            result = translate_sql_for_dialect(
                src_path.read_text(encoding="utf-8"),
                args.dialect,
            )
            print(result.sql_text, end="")
            return 0

    except (PolicyError, FixtureError, DialectError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
