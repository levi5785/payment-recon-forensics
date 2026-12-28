"""Property tests for SQLite runner, error handling, and pinned war-story regression."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from payment_recon_forensics.config import load_policy
from payment_recon_forensics.engine import run_forensics_audit
from payment_recon_forensics.models import FaultClass
from payment_recon_forensics.sql_runner import (
    FixtureError,
    build_sqlite_database,
    load_fixture_json,
)

ROOT = Path(__file__).resolve().parents[1]
POLICY = load_policy(ROOT / "config" / "recon_policy.json")


class TestSqlRunnerAndRegression(unittest.TestCase):
    def test_missing_fixture_file_raises_fixture_error(self) -> None:
        with self.assertRaises(FixtureError):
            load_fixture_json(ROOT / "data" / "fixtures" / "missing.json")

    def test_malformed_fixture_json_raises_fixture_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{invalid", encoding="utf-8")
            with self.assertRaises(FixtureError):
                load_fixture_json(bad)

    def test_fixture_missing_required_table_keys_raises_fixture_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "partial.json"
            bad.write_text('{"channel_events": []}', encoding="utf-8")
            with self.assertRaises(FixtureError):
                load_fixture_json(bad)

    def test_missing_sql_script_directory_raises_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty_fixture = {"channel_events": [], "gateway_events": [], "core_ledger": []}
            with self.assertRaises(FileNotFoundError):
                build_sqlite_database(empty_fixture, sql_dir=Path(tmp))

    def test_regression_duplicate_ignored_gateway_ack_does_not_trigger_false_positive(
        self,
    ) -> None:
        """Pinned war-story regression test.

        Earlier SQL view grouped gateway_events without filtering terminal
        DUPLICATE_IGNORED retry acknowledgments, misclassifying idempotent
        retries as duplicate_retry_netting faults.
        """
        fixture = {
            "channel_events": [
                {
                    "payment_id": "PAY-IDEM-REG-01",
                    "customer_id": "CUST-9001",
                    "beneficiary_hash": "1234567890abcdef",
                    "rail": "IMPS",
                    "currency": "INR",
                    "amount_cents": 35000,
                    "fee_cents": 15,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T11:00:00Z",
                    "idempotency_key": "IDEM-REG-01",
                    "status": "AUTHORIZED",
                    "ground_truth_fault": "clean",
                }
            ],
            "gateway_events": [
                {
                    "event_id": "GW-REG-01",
                    "payment_id": "PAY-IDEM-REG-01",
                    "rail": "IMPS",
                    "currency": "INR",
                    "amount_cents": 35000,
                    "fee_cents": 15,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T11:00:00Z",
                    "idempotency_key": "IDEM-REG-01",
                    "direction": "DEBIT",
                    "status": "SETTLED",
                },
                {
                    "event_id": "GW-REG-02",
                    "payment_id": "PAY-IDEM-REG-01",
                    "rail": "IMPS",
                    "currency": "INR",
                    "amount_cents": 35000,
                    "fee_cents": 15,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T11:00:10Z",
                    "idempotency_key": "IDEM-REG-01",
                    "direction": "DEBIT",
                    "status": "DUPLICATE_IGNORED",
                },
            ],
            "core_ledger": [
                {
                    "entry_id": "CORE-REG-01",
                    "payment_id": "PAY-IDEM-REG-01",
                    "customer_id": "CUST-9001",
                    "beneficiary_hash": "1234567890abcdef",
                    "rail": "IMPS",
                    "currency": "INR",
                    "signed_amount_cents": 35000,
                    "fee_cents": 15,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T11:00:01Z",
                    "entry_type": "DEBIT",
                    "status": "POSTED",
                }
            ],
        }
        report = run_forensics_audit(fixture, POLICY, fixture_name="regression")
        self.assertEqual(report.false_positive_count, 0)
        self.assertEqual(report.findings[0].predicted_fault, FaultClass.CLEAN)


if __name__ == "__main__":
    unittest.main()
