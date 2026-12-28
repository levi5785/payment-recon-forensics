# ADR-005: Measurement Boundary and Claims That Require Live Production Feeds

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

An offline portfolio repository running on a deterministic seeded fixture can prove mathematical and structural properties, but it cannot prove every operational property of a live core banking payment switch.

## Decision

Document explicitly which claims hold identically against production data and which claims remain outside the fixture's measurement boundary:

### Claims Identical Against Production Data
- **Aggregate cancellation blindness:** Any pair of equal-magnitude, opposite-sign leg errors within the same `(currency, rail)` bucket produces `$0.00` aggregate net difference in SQL regardless of whether the data came from SQLite, Oracle, or SQL Server.
- **Resolution-floor arithmetic:** The `1/N` floor, `3/N` Rule-of-Three upper bound, and required clean sample sizes (`58,907` clean transactions at `0.10%` prevalence) depend only on sample size and base rate.
- **Cutoff grace-window trade-off mechanics:** Tightening grace windows below normal rail batch latency increases false positives on legitimate late settlements; widening them admits real cross-cutoff leg splits.

### Claims That Require Live Banking Systems (Out of Fixture Scope)
1. **True production defect prevalence and real false-positive rate:** The fixture injects a 5.0% fault rate (60/1,200) to stress-test all six classes; real retail banking switches operate closer to 0.05% to 0.20% exception rates.
2. **Unsynchronized clock skew across settlement hops:** Fixture timestamps assume synchronized UTC clocks; production NEFT/RTGS/SWIFT hops can exhibit NTP drift that distorts lag calculations.
3. **Multi-hop correspondent FX fee schedules:** Real cross-border wire deductions (OUR/SHA/BEN) vary by intermediary bank and require external correspondent fee tables not modeled here.
4. **Live Oracle / SQL Server execution plan performance:** Query latency on 10M+ daily rows requires partitioned indexes and live execution plans on the target RDBMS.

## Consequences

- **Positive:** Reviewers see an honest engineering boundary rather than inflated claims derived from synthetic data.
- **Negative:** Production rollout requires a 30-day shadow-mode run against live read-only replicas to calibrate `cutoff_grace_minutes` and accumulate the clean sample size required by ADR-003.
