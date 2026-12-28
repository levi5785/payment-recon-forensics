"""Property tests for CLI exit codes, JSON/table output, and subcommands."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from payment_recon_forensics.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = str(ROOT / "data" / "fixtures" / "payment_batch_seed42.json")
POLICY = str(ROOT / "config" / "recon_policy.json")
VIEW_SQL = str(ROOT / "sql" / "03_leg_forensics_views.sql")


class TestCliBehavior(unittest.TestCase):
    def test_audit_returns_exit_code_2_when_reconciliation_faults_exist(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["audit", "--fixture", FIXTURE, "--policy", POLICY])
        self.assertEqual(code, 2)
        self.assertIn("BASELINE VS. FORENSICS COMPARISON", buf.getvalue())

    def test_audit_with_allow_faults_returns_exit_code_0(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["audit", "--fixture", FIXTURE, "--policy", POLICY, "--allow-faults"])
        self.assertEqual(code, 0)

    def test_audit_json_format_outputs_parseable_report_with_prevalence_curve(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(
                [
                    "audit",
                    "--fixture",
                    FIXTURE,
                    "--policy",
                    POLICY,
                    "--format",
                    "json",
                    "--allow-faults",
                ]
            )
        self.assertEqual(code, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["total_payments"], 1200)
        self.assertEqual(payload["net_zero_true_faults"], 42)
        self.assertEqual(len(payload["prevalence_posture"]), 5)

    def test_audit_returns_exit_code_0_on_all_clean_fixture(self) -> None:
        clean_batch = {
            "channel_events": [
                {
                    "payment_id": "PAY-CLEAN-1",
                    "customer_id": "CUST-1",
                    "beneficiary_hash": "abcd1234abcd1234",
                    "rail": "NEFT",
                    "currency": "INR",
                    "amount_cents": 10000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T10:00:00Z",
                    "idempotency_key": "IDEM-C1",
                    "status": "AUTHORIZED",
                    "ground_truth_fault": "clean",
                }
            ],
            "gateway_events": [
                {
                    "event_id": "GW-C1",
                    "payment_id": "PAY-CLEAN-1",
                    "rail": "NEFT",
                    "currency": "INR",
                    "amount_cents": 10000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T10:00:00Z",
                    "idempotency_key": "IDEM-C1",
                    "direction": "DEBIT",
                    "status": "SETTLED",
                }
            ],
            "core_ledger": [
                {
                    "entry_id": "CORE-C1",
                    "payment_id": "PAY-CLEAN-1",
                    "customer_id": "CUST-1",
                    "beneficiary_hash": "abcd1234abcd1234",
                    "rail": "NEFT",
                    "currency": "INR",
                    "signed_amount_cents": 10000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T10:00:01Z",
                    "entry_type": "DEBIT",
                    "status": "POSTED",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "clean.json"
            p.write_text(json.dumps(clean_batch), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["audit", "--fixture", str(p), "--policy", POLICY])
        self.assertEqual(code, 0)

    def test_audit_returns_exit_code_1_when_fixture_is_missing(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["audit", "--fixture", "nonexistent.json", "--policy", POLICY])
        self.assertEqual(code, 1)
        self.assertIn("ERROR:", err.getvalue())

    def test_generate_fixture_subcommand_writes_requested_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "gen.json"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(
                    ["generate-fixture", "--output", str(out), "--seed", "11", "--count", "150"]
                )
            self.assertEqual(code, 0)
            self.assertIn("Wrote 150 payments", buf.getvalue())
            self.assertTrue(out.is_file())

    def test_translate_sql_subcommand_outputs_oracle_view_syntax(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["translate-sql", "--sql-file", VIEW_SQL, "--dialect", "oracle"])
        self.assertEqual(code, 0)
        self.assertIn("CREATE OR REPLACE VIEW", buf.getvalue())

    def test_translate_sql_returns_exit_code_1_for_missing_sql_file(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["translate-sql", "--sql-file", "missing.sql", "--dialect", "oracle"])
        self.assertEqual(code, 1)
        self.assertIn("ERROR:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
