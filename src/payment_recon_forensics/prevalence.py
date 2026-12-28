"""Resolution-floor and prevalence-adjusted precision calculator.

A measured zero false-positive count over N clean transactions is never zero:
it establishes only a resolution floor (1 / N) and a Rule-of-Three 95% upper
confidence bound (3 / N). This module prices auto-blocking precision against
real-world banking defect prevalence and computes required sample sizes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PrevalencePoint:
    """Precision bound at one real-world defect prevalence rate."""

    prevalence: float
    observed_fpr: float
    resolution_floor_fpr: float
    rule_of_three_upper_fpr: float
    recall: float
    ppv_at_resolution_floor: float
    ppv_at_upper_bound: float
    auto_block_supported: bool
    required_clean_samples_for_auto_block: int


def compute_resolution_floor(clean_count: int) -> float:
    """Return the minimum detectable false-positive rate (1 / N_clean)."""
    if clean_count <= 0:
        raise ValueError("clean_count must be positive")
    return 1.0 / float(clean_count)


def compute_upper_fpr_bound(false_positives: int, clean_count: int) -> float:
    """Return a conservative upper bound on FPR (Rule of Three when FP == 0)."""
    if clean_count <= 0:
        raise ValueError("clean_count must be positive")
    if false_positives < 0 or false_positives > clean_count:
        raise ValueError("false_positives must lie in [0, clean_count]")
    if false_positives == 0:
        return min(1.0, 3.0 / float(clean_count))
    # Wilson score 95% upper bound for non-zero false positives.
    z = 1.959963984540054
    p = false_positives / float(clean_count)
    denom = 1.0 + (z * z) / clean_count
    center = p + (z * z) / (2.0 * clean_count)
    margin = z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * clean_count)) / clean_count)
    return min(1.0, (center + margin) / denom)


def bayes_ppv(prevalence: float, recall: float, fpr: float) -> float:
    """Compute positive predictive value (precision) at a given base rate."""
    if not (0.0 < prevalence < 1.0):
        raise ValueError("prevalence must lie strictly in (0, 1)")
    tp_rate = prevalence * recall
    fp_rate = (1.0 - prevalence) * fpr
    denom = tp_rate + fp_rate
    if denom == 0.0:
        return 0.0
    return tp_rate / denom


def required_clean_samples(
    prevalence: float,
    recall: float,
    min_precision: float,
    use_rule_of_three: bool = True,
) -> int:
    """Compute minimum zero-FP clean sample size needed to justify auto-blocking."""
    if not (0.0 < prevalence < 1.0):
        raise ValueError("prevalence must lie strictly in (0, 1)")
    if not (0.0 < min_precision < 1.0):
        raise ValueError("min_precision must lie strictly in (0, 1)")
    if recall <= 0.0:
        raise ValueError("recall must be positive")

    max_allowed_fpr = (prevalence * recall * (1.0 - min_precision)) / (
        (1.0 - prevalence) * min_precision
    )
    numerator = 3.0 if use_rule_of_three else 1.0
    return int(math.ceil(numerator / max_allowed_fpr))


def evaluate_prevalence_curve(
    false_positives: int,
    clean_count: int,
    recall: float,
    prevalence_grid: tuple[float, ...],
    min_precision: float,
) -> tuple[PrevalencePoint, ...]:
    """Price detector precision across a real-world prevalence grid."""
    observed_fpr = false_positives / float(clean_count)
    floor_fpr = max(observed_fpr, compute_resolution_floor(clean_count))
    upper_fpr = compute_upper_fpr_bound(false_positives, clean_count)

    points: list[PrevalencePoint] = []
    for prev in prevalence_grid:
        ppv_floor = bayes_ppv(prev, recall, floor_fpr)
        ppv_upper = bayes_ppv(prev, recall, upper_fpr)
        n_req = required_clean_samples(prev, recall, min_precision, use_rule_of_three=True)
        points.append(
            PrevalencePoint(
                prevalence=prev,
                observed_fpr=observed_fpr,
                resolution_floor_fpr=floor_fpr,
                rule_of_three_upper_fpr=upper_fpr,
                recall=recall,
                ppv_at_resolution_floor=ppv_floor,
                ppv_at_upper_bound=ppv_upper,
                auto_block_supported=ppv_upper >= min_precision,
                required_clean_samples_for_auto_block=n_req,
            )
        )
    return tuple(points)
