"""Property tests for the six-class forensics engine and aggregate SQL blind spot."""

from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path

from payment_recon_forensics.config import load_policy
from payment_recon_forensics.engine import run_forensics_audit
from payment_recon_forensics.fixture_generator import generate_payment_fixture
from payment_recon_forensics.models import FaultClass

ROOT = Path(__file__).resolve().parents[1]
POLICY = load_policy(ROOT / "config" / "recon_policy.json")


class TestEngineFaults(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = generate_payment_fixture(seed=42, total_payments=1200)
        cls.report = run_forensics_audit(cls.fixture, POLICY, fixture_name="seed42")

    def test_baseline_aggregate_sql_misses_all_42_net_zero_masked_faults(self) -> None:
        self.assertEqual(self.report.net_zero_true_faults, 42)
        self.assertEqual(self.report.baseline_flagged_buckets, 2)

    def test_forensics_engine_detects_all_42_net_zero_masked_faults(self) -> None:
        self.assertEqual(self.report.net_zero_detected_faults, 42)

    def test_forensics_engine_achieves_zero_false_positives_on_default_policy(self) -> None:
        self.assertEqual(self.report.false_positive_count, 0)
        self.assertEqual(self.report.clean_count, 1140)

    def test_sub_threshold_1c_fee_drift_is_honestly_reported_as_two_false_negatives(self) -> None:
        self.assertEqual(self.report.true_positive_count, 58)
        self.assertEqual(self.report.false_negative_count, 2)
        missed = [
            f
            for f in self.report.findings
            if f.ground_truth_fault != "clean" and f.predicted_fault == FaultClass.CLEAN
        ]
        self.assertEqual(len(missed), 2)
        self.assertTrue(
            all(f.ground_truth_fault == FaultClass.FEE_ROUNDING_DRIFT.value for f in missed)
        )

    def test_lowering_fee_alert_to_1c_catches_all_60_faults_but_adds_10_false_positives(
        self,
    ) -> None:
        strict_policy = replace(POLICY, fee_rounding_alert_cents=1)
        strict_report = run_forensics_audit(self.fixture, strict_policy, fixture_name="strict")
        self.assertEqual(strict_report.true_positive_count, 60)
        self.assertEqual(strict_report.false_negative_count, 0)
        self.assertEqual(strict_report.false_positive_count, 10)

    def test_tightening_cutoff_grace_to_5m_triggers_false_positives_on_slow_neft(self) -> None:
        tight_policy = replace(POLICY, cutoff_grace_minutes=5)
        tight_report = run_forensics_audit(self.fixture, tight_policy, fixture_name="tight")
        self.assertEqual(tight_report.false_positive_count, 14)

    def test_exact_fault_class_attribution_is_100_percent_on_all_detected_faults(self) -> None:
        self.assertEqual(self.report.exact_class_matches, self.report.true_positive_count)

    def test_offsetting_reversal_pairs_are_all_classified_and_marked_net_zero(self) -> None:
        items = [
            f
            for f in self.report.findings
            if f.predicted_fault == FaultClass.OFFSETTING_REVERSAL_PAIR
        ]
        self.assertEqual(len(items), 12)
        self.assertTrue(all(f.net_zero_masked for f in items))

    def test_cross_cutoff_leg_splits_are_all_classified_and_marked_net_zero(self) -> None:
        items = [
            f
            for f in self.report.findings
            if f.predicted_fault == FaultClass.CROSS_CUTOFF_LEG_SPLIT
        ]
        self.assertEqual(len(items), 12)
        self.assertTrue(all(f.net_zero_masked for f in items))

    def test_duplicate_retry_netting_pairs_are_all_classified_and_marked_net_zero(self) -> None:
        items = [
            f
            for f in self.report.findings
            if f.predicted_fault == FaultClass.DUPLICATE_RETRY_NETTING
        ]
        self.assertEqual(len(items), 10)
        self.assertTrue(all(f.net_zero_masked for f in items))

    def test_silent_beneficiary_swaps_have_zero_leg_diff_and_are_still_caught(self) -> None:
        items = [
            f
            for f in self.report.findings
            if f.predicted_fault == FaultClass.SILENT_BENEFICIARY_SWAP
        ]
        self.assertEqual(len(items), 8)
        self.assertTrue(all(f.leg_diff_cents == 0 for f in items))
        self.assertTrue(all(f.net_zero_masked for f in items))

    def test_orphan_gateway_legs_are_caught_and_not_marked_net_zero(self) -> None:
        items = [
            f
            for f in self.report.findings
            if f.predicted_fault == FaultClass.ORPHAN_GATEWAY_LEG
        ]
        self.assertEqual(len(items), 8)
        self.assertTrue(all(not f.net_zero_masked for f in items))

    def test_unpaired_reversal_imbalance_still_flags_without_net_zero_mask(self) -> None:
        single = {
            "channel_events": [
                {
                    "payment_id": "PAY-UNPAIRED-1",
                    "customer_id": "CUST-1",
                    "beneficiary_hash": "aaaa1111bbbb2222",
                    "rail": "WIRE",
                    "currency": "USD",
                    "amount_cents": 50000,
                    "fee_cents": 25,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "idempotency_key": "IDEM-1",
                    "status": "AUTHORIZED",
                    "ground_truth_fault": "offsetting_reversal_pair",
                }
            ],
            "gateway_events": [
                {
                    "event_id": "GW-1",
                    "payment_id": "PAY-UNPAIRED-1",
                    "rail": "WIRE",
                    "currency": "USD",
                    "amount_cents": 50000,
                    "fee_cents": 25,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "idempotency_key": "IDEM-1",
                    "direction": "DEBIT",
                    "status": "SETTLED",
                },
                {
                    "event_id": "GW-2",
                    "payment_id": "PAY-UNPAIRED-1",
                    "rail": "WIRE",
                    "currency": "USD",
                    "amount_cents": 50000,
                    "fee_cents": 0,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:02:00Z",
                    "idempotency_key": "IDEM-1",
                    "direction": "REVERSAL",
                    "status": "SETTLED",
                },
            ],
            "core_ledger": [
                {
                    "entry_id": "CORE-1",
                    "payment_id": "PAY-UNPAIRED-1",
                    "customer_id": "CUST-1",
                    "beneficiary_hash": "aaaa1111bbbb2222",
                    "rail": "WIRE",
                    "currency": "USD",
                    "signed_amount_cents": 50000,
                    "fee_cents": 25,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "entry_type": "DEBIT",
                    "status": "POSTED",
                }
            ],
        }
        rep = run_forensics_audit(single, POLICY, fixture_name="unpaired-rev")
        self.assertEqual(rep.findings[0].predicted_fault, FaultClass.OFFSETTING_REVERSAL_PAIR)
        self.assertFalse(rep.findings[0].net_zero_masked)

    def test_unpaired_duplicate_debit_still_flags_without_net_zero_mask(self) -> None:
        single = {
            "channel_events": [
                {
                    "payment_id": "PAY-DUP-ONLY",
                    "customer_id": "CUST-2",
                    "beneficiary_hash": "cccc3333dddd4444",
                    "rail": "IMPS",
                    "currency": "INR",
                    "amount_cents": 20000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "idempotency_key": "IDEM-2",
                    "status": "AUTHORIZED",
                    "ground_truth_fault": "duplicate_retry_netting",
                }
            ],
            "gateway_events": [
                {
                    "event_id": "GW-10",
                    "payment_id": "PAY-DUP-ONLY",
                    "rail": "IMPS",
                    "currency": "INR",
                    "amount_cents": 20000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "idempotency_key": "IDEM-2",
                    "direction": "DEBIT",
                    "status": "SETTLED",
                }
            ],
            "core_ledger": [
                {
                    "entry_id": "CORE-10",
                    "payment_id": "PAY-DUP-ONLY",
                    "customer_id": "CUST-2",
                    "beneficiary_hash": "cccc3333dddd4444",
                    "rail": "IMPS",
                    "currency": "INR",
                    "signed_amount_cents": 20000,
                    "fee_cents": 10,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:00:00Z",
                    "entry_type": "DEBIT",
                    "status": "POSTED",
                },
                {
                    "entry_id": "CORE-11",
                    "payment_id": "PAY-DUP-ONLY",
                    "customer_id": "CUST-2",
                    "beneficiary_hash": "cccc3333dddd4444",
                    "rail": "IMPS",
                    "currency": "INR",
                    "signed_amount_cents": 20000,
                    "fee_cents": 0,
                    "business_date": "2026-06-15",
                    "timestamp_utc": "2026-06-15T12:01:00Z",
                    "entry_type": "DEBIT",
                    "status": "POSTED",
                },
            ],
        }
        rep = run_forensics_audit(single, POLICY, fixture_name="unpaired-dup")
        self.assertEqual(rep.findings[0].predicted_fault, FaultClass.DUPLICATE_RETRY_NETTING)
        self.assertFalse(rep.findings[0].net_zero_masked)


if __name__ == "__main__":
    unittest.main()
