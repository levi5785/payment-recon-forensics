"""Property tests for resolution-floor, Rule-of-Three, and prevalence-adjusted PPV."""

from __future__ import annotations

import unittest

from payment_recon_forensics.prevalence import (
    bayes_ppv,
    compute_resolution_floor,
    compute_upper_fpr_bound,
    evaluate_prevalence_curve,
    required_clean_samples,
)


class TestPrevalenceAndFloor(unittest.TestCase):
    def test_resolution_floor_equals_inverse_clean_sample_size(self) -> None:
        self.assertAlmostEqual(compute_resolution_floor(1140), 1.0 / 1140.0, places=9)

    def test_resolution_floor_rejects_non_positive_clean_count(self) -> None:
        with self.assertRaises(ValueError):
            compute_resolution_floor(0)

    def test_rule_of_three_upper_bound_for_zero_false_positives(self) -> None:
        self.assertAlmostEqual(compute_upper_fpr_bound(0, 1140), 3.0 / 1140.0, places=9)

    def test_wilson_upper_bound_increases_when_false_positives_are_non_zero(self) -> None:
        zero_bound = compute_upper_fpr_bound(0, 1140)
        nonzero_bound = compute_upper_fpr_bound(10, 1140)
        self.assertGreater(nonzero_bound, zero_bound)

    def test_upper_fpr_bound_rejects_invalid_counts(self) -> None:
        with self.assertRaises(ValueError):
            compute_upper_fpr_bound(-1, 100)
        with self.assertRaises(ValueError):
            compute_upper_fpr_bound(101, 100)
        with self.assertRaises(ValueError):
            compute_upper_fpr_bound(0, 0)

    def test_bayes_ppv_decreases_monotonically_as_prevalence_drops(self) -> None:
        high = bayes_ppv(0.05, 0.967, 0.00263)
        mid = bayes_ppv(0.01, 0.967, 0.00263)
        low = bayes_ppv(0.001, 0.967, 0.00263)
        self.assertGreater(high, mid)
        self.assertGreater(mid, low)

    def test_bayes_ppv_rejects_boundary_prevalence_values(self) -> None:
        with self.assertRaises(ValueError):
            bayes_ppv(0.0, 0.95, 0.01)
        with self.assertRaises(ValueError):
            bayes_ppv(1.0, 0.95, 0.01)

    def test_bayes_ppv_returns_zero_when_both_recall_and_fpr_are_zero(self) -> None:
        self.assertEqual(bayes_ppv(0.01, 0.0, 0.0), 0.0)

    def test_required_clean_samples_grows_at_lower_prevalence(self) -> None:
        n_5pct = required_clean_samples(0.05, 58 / 60, 0.95)
        n_01pct = required_clean_samples(0.001, 58 / 60, 0.95)
        self.assertGreater(n_01pct, 50_000)
        self.assertLess(n_5pct, 1_500)

    def test_required_clean_samples_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            required_clean_samples(0.0, 0.95, 0.95)
        with self.assertRaises(ValueError):
            required_clean_samples(0.01, 0.95, 1.0)
        with self.assertRaises(ValueError):
            required_clean_samples(0.01, 0.0, 0.95)

    def test_prevalence_curve_marks_low_prevalence_auto_block_as_unsupported(self) -> None:
        curve = evaluate_prevalence_curve(
            false_positives=0,
            clean_count=1140,
            recall=58 / 60,
            prevalence_grid=(0.0005, 0.001, 0.005, 0.01, 0.05),
            min_precision=0.95,
        )
        unsupported = [pt for pt in curve if not pt.auto_block_supported]
        supported = [pt for pt in curve if pt.auto_block_supported]
        self.assertEqual(len(unsupported), 4)
        self.assertEqual(len(supported), 1)
        self.assertEqual(supported[0].prevalence, 0.05)


if __name__ == "__main__":
    unittest.main()
