"""Property tests for reconciliation policy loading and strict boundary validation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from payment_recon_forensics.config import PolicyError, load_policy, validate_policy_dict

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POLICY = ROOT / "config" / "recon_policy.json"


def _base_policy_dict() -> dict:
    return json.loads(DEFAULT_POLICY.read_text(encoding="utf-8"))


class TestPolicyValidation(unittest.TestCase):
    def test_committed_policy_file_loads_without_errors(self) -> None:
        policy = load_policy(DEFAULT_POLICY)
        self.assertEqual(policy.policy_version, "1.0.0")
        self.assertEqual(policy.cutoff_grace_minutes, 15)
        self.assertEqual(policy.fee_rounding_alert_cents, 2)

    def test_missing_policy_file_raises_policy_error(self) -> None:
        with self.assertRaises(PolicyError):
            load_policy(ROOT / "config" / "does_not_exist.json")

    def test_malformed_json_in_policy_file_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text("{not-json", encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(bad)

    def test_non_object_policy_root_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "list.json"
            bad.write_text("[1, 2, 3]", encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(bad)

    def test_missing_required_policy_key_is_rejected(self) -> None:
        raw = _base_policy_dict()
        del raw["cutoff_grace_minutes"]
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_negative_aggregate_tolerance_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["aggregate_tolerance_cents"] = -1
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_zero_fee_rounding_alert_threshold_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["fee_rounding_alert_cents"] = 0
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_negative_cutoff_grace_minutes_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["cutoff_grace_minutes"] = -5
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_excessive_cutoff_grace_minutes_over_240_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["cutoff_grace_minutes"] = 241
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_invalid_cutoff_hour_outside_0_to_23_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["cutoff_hour_utc"] = 24
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_auto_block_min_precision_below_half_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["auto_block_min_precision"] = 0.49
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_confidence_level_at_one_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["confidence_level"] = 1.0
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_unknown_rail_in_settlement_windows_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["rail_settlement_windows_minutes"]["CRYPTO"] = 5
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_non_positive_rail_settlement_window_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["rail_settlement_windows_minutes"]["IMPS"] = 0
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_missing_required_rail_settlement_window_is_rejected(self) -> None:
        raw = _base_policy_dict()
        del raw["rail_settlement_windows_minutes"]["NEFT"]
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_non_dict_rail_settlement_windows_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["rail_settlement_windows_minutes"] = ["NEFT"]
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_empty_prevalence_grid_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["prevalence_grid"] = []
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)

    def test_out_of_range_prevalence_entry_is_rejected(self) -> None:
        raw = _base_policy_dict()
        raw["prevalence_grid"] = [0.0, 0.01]
        with self.assertRaises(PolicyError):
            validate_policy_dict(raw)


if __name__ == "__main__":
    unittest.main()
