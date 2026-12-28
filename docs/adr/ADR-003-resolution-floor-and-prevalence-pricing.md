# ADR-003: Resolution-Floor Pricing and Prevalence-Adjusted Auto-Block Gates

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

On the seeded 1,200-payment fixture, the forensics engine produces 0 false positives across 1,140 clean payments. Naively plugging `FPR = 0.0` into Bayes' theorem yields 100.0% precision at every defect prevalence, which would rubber-stamp automated settlement blocking in production.

## Decision

Treat every measured zero false-positive count as an upper bound rather than zero:
1. Compute the **resolution floor** (`1 / N_clean = 0.088%` at `N = 1,140`).
2. Compute the **Rule-of-Three 95% upper FPR bound** (`3 / N_clean = 0.263%` at `N = 1,140`).
3. Price Positive Predictive Value (PPV) across a five-point real-world banking prevalence grid (`0.05%` to `5.00%`) and report the exact clean sample size `N_required` needed to justify an automated settlement block at `>= 95.0%` PPV.

## Consequences

- **Positive:** Prevents premature automation. At realistic 0.10% banking fault prevalence, worst-case PPV drops to `26.9%` (`4 of 5` prevalence tiers are `UNSUPPORTED`), proving that at least `58,907` zero-FP clean transactions are required before enabling unattended settlement blocks.
- **Negative:** Requires operations teams to run the tool in alert-and-triage mode (not auto-block mode) until shadow-mode validation accumulates the required clean volume.
