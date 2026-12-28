"""Property tests for seeded payment batch fixture determinism and structure."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from payment_recon_forensics.fixture_generator import generate_payment_fixture, write_fixture
from payment_recon_forensics.models import FaultClass

ROOT = Path(__file__).resolve().parents[1]
COMMITTED_FIXTURE = ROOT / "data" / "fixtures" / "payment_batch_seed42.json"


class TestFixtureDeterminism(unittest.TestCase):
    def test_same_seed_produces_byte_identical_fixture_payloads(self) -> None:
        first = generate_payment_fixture(seed=42, total_payments=1200)
        second = generate_payment_fixture(seed=42, total_payments=1200)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_different_seeds_produce_distinct_payment_amounts(self) -> None:
        a = generate_payment_fixture(seed=42, total_payments=200)
        b = generate_payment_fixture(seed=99, total_payments=200)
        self.assertNotEqual(
            [row["amount_cents"] for row in a["channel_events"][:20]],
            [row["amount_cents"] for row in b["channel_events"][:20]],
        )

    def test_committed_fixture_matches_fresh_generation_for_seed_42(self) -> None:
        committed = json.loads(COMMITTED_FIXTURE.read_text(encoding="utf-8"))
        fresh = generate_payment_fixture(seed=42, total_payments=1200)
        self.assertEqual(committed, fresh)

    def test_fixture_contains_exact_expected_payment_and_fault_counts(self) -> None:
        fixture = generate_payment_fixture(seed=42, total_payments=1200)
        self.assertEqual(len(fixture["channel_events"]), 1200)
        faults = [
            row for row in fixture["channel_events"] if row["ground_truth_fault"] != "clean"
        ]
        self.assertEqual(len(faults), 60)

    def test_fixture_covers_all_six_non_clean_fault_classes(self) -> None:
        fixture = generate_payment_fixture(seed=42, total_payments=1200)
        present = {row["ground_truth_fault"] for row in fixture["channel_events"]}
        expected = {fc.value for fc in FaultClass}
        self.assertEqual(present, expected)

    def test_fixture_includes_all_four_banking_rails_and_three_currencies(self) -> None:
        fixture = generate_payment_fixture(seed=42, total_payments=1200)
        rails = {row["rail"] for row in fixture["channel_events"]}
        currencies = {row["currency"] for row in fixture["channel_events"]}
        self.assertEqual(rails, {"NEFT", "RTGS", "IMPS", "WIRE"})
        self.assertEqual(currencies, {"USD", "AED", "INR"})

    def test_fixture_rejects_total_payments_below_minimum_floor(self) -> None:
        with self.assertRaises(ValueError):
            generate_payment_fixture(seed=42, total_payments=50)

    def test_write_fixture_persists_valid_json_to_nested_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "batch.json"
            written = write_fixture(target, seed=7, total_payments=150)
            loaded = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(written, loaded)
            self.assertEqual(len(loaded["channel_events"]), 150)


if __name__ == "__main__":
    unittest.main()
