<p align="center">
  <img src="docs/banner.svg" alt="payment-recon-forensics hero banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/levi5785/payment-recon-forensics/actions/workflows/ci.yml"><img src="https://github.com/levi5785/payment-recon-forensics/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
  <a href="https://levi5785.github.io/payment-recon-forensics/"><img src="https://img.shields.io/badge/Interactive-Explorer-38BDF8?style=flat" alt="Interactive Explorer"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-3776AB?style=flat" alt="Python 3.11-3.13"></a>
  <a href="docs/metrics.json"><img src="https://img.shields.io/badge/Tests-72%20passing%20(98.3%25%20cov)-10B981?style=flat" alt="72 tests passing, 98.3% coverage"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-64748B?style=flat" alt="MIT License"></a>
</p>

<p align="center">
  <strong>An end-of-day SQL balance check sees net credits equal net debits, so it structurally cannot detect paired net-zero ledger faults across banking payment rails.</strong>
</p>

## The Structural Impossibility

Four questions this repository answers that a traditional end-of-day SQL reconciliation query cannot:

1. When `SUM(gateway_net) - SUM(core_net)` equals `$0.00`, how many individual customer accounts are still wrong because offsetting reversals, duplicate retry debits, or cross-cutoff leg splits cancelled out in aggregate?
2. When every amount matches to the cent on both the aggregate and per-payment level, did the core banking ledger credit the beneficiary hash authorized on the digital channel?
3. When a detector achieves 0 false positives on 1,140 clean payments, does that sample actually justify automated settlement blocking at real-world banking defect prevalence?
4. How many legitimate slow NEFT batch settlements turn into false alarms when operations tightens the cutoff grace window from 15 minutes to 5 minutes?

## The Uncomfortable Numbers

- **42 of 60 injected faults (70.0% invisible)** cancel out to `$0.00` aggregate balance difference; the baseline end-of-day SQL balance view flags only 2 buckets across the entire 1,200 payments (`$328,227.81` volume).
- **The forensics engine itself misses 2 sub-threshold faults:** it catches **58 of 60 faults (96.7% recall, 100.0% exact attribution, 0 false positives)** under the default 2-cent fee policy. Lowering the fee alert to 1 cent catches all 60 faults but **adds 10 false positives** on benign FX display rounding.
- **4 of 5 prevalence tiers fail the auto-block gate:** zero observed false positives over 1,140 clean payments proves only a **0.088% resolution floor** (`1/1,140`) and a **0.263% upper FPR** (`3/1,140` Rule of Three). At realistic `0.10%` banking fault prevalence, worst-case precision **drops to 26.9%**, requiring **58,907 clean transactions** with zero false positives before automated settlement blocking is statistically supported.
- **Credibility check:** **72 tests**, **98.3% line coverage**, zero runtime dependencies, zero network calls, and every figure above is machine-checked directly against this README by `tools/check_numbers.py` in CI.

## Quickstart

Prerequisites: Python 3.11+ (zero external runtime packages required; `PyYAML`, `matplotlib`, and `Pillow` are only needed for optional YAML validation or regenerating charts).

```bash
git clone https://github.com/levi5785/payment-recon-forensics.git
cd payment-recon-forensics

# 1. Produce the headline comparison table in one command
PYTHONPATH=src python3 -m payment_recon_forensics.cli audit \
  --fixture data/fixtures/payment_batch_seed42.json \
  --policy config/recon_policy.json \
  --allow-faults

# 2. Verify hygiene, lint, 72 tests, coverage, and README receipts offline
make verify
```

On Windows Command Prompt (`cmd.exe`) without GNU `make`:

```bat
verify.bat
```

## Claim 1: Aggregate EOD SQL Hides 70.0% of Multi-Rail Faults Behind `$0.00` Diffs

End-of-day balance reconciliation groups settled gateway volume and posted core ledger volume by `(currency, rail)` (`sql/02_aggregate_baseline.sql`). Any fault whose legs sum to zero within a bucket disappears completely.

| Check Method | Faults Caught | Missed / Blind | False Positives | Exact Attribution |
| :--- | ---: | ---: | ---: | ---: |
| End-of-Day Aggregate SQL (`v_aggregate_eod_baseline`) | 2 buckets | 42 of 60 net-zero legs | 0 | N/A |
| Leg-Level Forensics (`v_payment_leg_summary` + Engine) | 58 of 60 faults | 2 sub-threshold 1c legs | 0 | 58/58 (100.0% exact) |

### Six-Class Fault Breakdown (Seed-42 Multi-Rail Batch)

| Fault Class | Ground Truth | Forensics Predicted | Net-Zero Masked (`$0.00` EOD) | Mechanism |
| :--- | ---: | ---: | ---: | :--- |
| `offsetting_reversal_pair` | 12 | 12 | 12 | Missed reversal (`+X`) offset by erroneous reversal (`-X`) |
| `cross_cutoff_leg_split` | 12 | 12 | 12 | Gateway posts on Day T; core posts on Day T+1 past grace |
| `duplicate_retry_netting` | 10 | 10 | 10 | Core double-debit (`+X`) netted by unposted leg (`-X`) |
| `silent_beneficiary_swap` | 8 | 8 | 8 | Exact `$0.00` leg diff; core beneficiary hash mismatches channel |
| `fee_rounding_drift` | 10 | 8 | 0 | 8 legs >= 2c caught; 2 legs at 1c intentionally unalerted |
| `orphan_gateway_leg` | 8 | 8 | 0 | Settled gateway debit with zero core ledger posting |

### The Cost vs. What It Buys (Fee Threshold Trade-Off)

| Policy Setting (`fee_rounding_alert_cents`) | Faults Caught | Missed Faults | False Positives on Benign FX | Operational Posture |
| :--- | ---: | ---: | ---: | :--- |
| `2` cents (Default) | 58 / 60 (96.7% recall) | 2 (1c drift) | 0 | Zero alert fatigue on FX rounding |
| `1` cent (Strict) | 60 / 60 (100.0%) | 0 | 10 | Unacceptable manual ops triage load |

## Claim 2: Zero False Positives Over 1,140 Clean Payments Does Not Justify Auto-Blocking

A measured zero over 1,140 clean payments is not zero. Under the Rule of Three (`3 / N_clean`), true false-positive rate can still be as high as `0.263%`. Pricing Positive Predictive Value (PPV) against real-world banking defect prevalence reveals that 4 of 5 prevalence tiers cannot clear a `95.0%` auto-block precision gate ([ADR-003](docs/adr/ADR-003-resolution-floor-and-prevalence-pricing.md)).

| Real-World Prevalence | Resolution-Floor PPV (`1/1,140`) | Rule-of-Three Upper-FPR PPV (`3/1,140`) | Auto-Block Gate (`>= 95%`) | Clean Transactions Needed |
| ---: | ---: | ---: | :--- | ---: |
| 0.05% | 35.5% | 15.5% | UNSUPPORTED | 117,873 |
| 0.10% | 52.5% | 26.9% | UNSUPPORTED | 58,907 |
| 0.50% | 84.7% | 64.9% | UNSUPPORTED | 11,735 |
| 1.00% | 91.8% | 78.8% | UNSUPPORTED | 5,838 |
| 5.00% | 98.3% | 95.1% | SUPPORTED | 1,121 |

## Claim 3: Cutoff Grace Windows Trade Slow-NEFT False Positives Against Escaped Splits

Experiment 4 sweeps `cutoff_grace_minutes` across five settings on the same 1,200-payment batch (which contains 14 legitimate slow NEFT batch settlements completing 8 to 12 minutes across the 17:00 UTC cutoff alongside 12 true `cross_cutoff_leg_split` faults lagging 22 to 48 minutes):

| `cutoff_grace_minutes` | Cross-Cutoff Splits Caught | False Positives (Slow NEFT) | Total False Negatives |
| ---: | ---: | ---: | ---: |
| 5 min | 12 / 12 | 14 false positives on slow NEFT | 2 |
| 10 min | 12 / 12 | 5 | 2 |
| **15 min (Default)** | **12 / 12** | **0** | **2** |
| 25 min | 10 / 12 | 0 | 4 |
| 45 min | 0/12 cross-cutoff | 0 | 14 |

## The Bugs the Measurement Found

1. **Idempotent gateway retries misclassified as duplicate debits (`18` false positives):** The initial draft of `sql/03_leg_forensics_views.sql` counted every row in `gateway_events` per `payment_id`. When the hard benign corpus ran, all 18 payments with a harmless `DUPLICATE_IGNORED` gateway acknowledgment were flagged as `duplicate_retry_netting`. Filtering `WHERE status NOT IN ('DUPLICATE_IGNORED', 'HEARTBEAT_ACK')` inside the SQL view eliminated all 18 false positives, and the regression is permanently pinned in `tests/test_sql_runner_and_regression.py` ([ADR-002](docs/adr/ADR-002-deterministic-six-class-fault-taxonomy.md)).
2. **Optional RDBMS driver imports hiding invalid configuration:** Calling a live Oracle (`oracledb`) or SQL Server (`pyodbc`) adapter before validating the dialect name and DSN produces misleading `ModuleNotFoundError` tracebacks on driver-free CI runners. Input validation now executes strictly before optional driver import, pinned via `builtins.__import__` monkeypatching in `tests/test_dialect_adapter.py` ([ADR-004](docs/adr/ADR-004-sql-dialect-wire-adapter-contract.md)).

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="payment-recon-forensics architecture diagram" width="100%">
</p>

```mermaid-source
flowchart LR
  CH[channel_events] --> V2[v_payment_leg_summary]
  GW[gateway_events] --> V1[v_aggregate_eod_baseline]
  GW --> V2
  CL[core_ledger] --> V1
  CL --> V2
  V2 --> ENG[Six-Class Forensics Engine]
  V1 -.-> ENG
  ENG --> PREV[Resolution-Floor & Prevalence Gate]
  ENG --> ADPT[Oracle / SQL Server Dialect Adapter]
  PREV --> OUT[CLI Exit Codes, docs/metrics.json, docs/index.html]
```

## Evidence

### Six-Class Detection vs. Net-Zero Blind Spot
<p align="center">
  <img src="docs/charts/fault_detection_comparison.png" alt="Six-class fault detection comparison chart" width="96%">
</p>

### Prevalence Precision Curve and Cutoff Sensitivity
<p align="center">
  <img src="docs/charts/net_zero_escape_breakdown.png" alt="Prevalence PPV and cutoff grace sensitivity chart" width="96%">
</p>

### Terminal Replay
Replay generated from real captured CLI stdout paced by measured command durations (see [`docs/video/manifest.json`](docs/video/manifest.json) for every command, exit code, and duration, or download [`docs/video/demo.mp4`](docs/video/demo.mp4) for full resolution).

<p align="center">
  <img src="docs/video/demo.gif" alt="CLI replay of payment-recon-forensics audit and SQL dialect translation" width="90%">
</p>

## The Seeded Multi-Rail Corpus

`data/fixtures/payment_batch_seed42.json` contains **1,200 payments** across four banking rails (`NEFT`, `RTGS`, `IMPS`, `WIRE`) and three currencies (`USD`, `AED`, `INR`), totaling `$328,227.81` equivalent. To prevent an artificially easy benchmark, the 1,140 clean payments deliberately include **42 hard benign edge cases**:

- **18 idempotent gateway retries** carrying a `DUPLICATE_IGNORED` status row alongside a `SETTLED` row.
- **14 slow legitimate NEFT batch settlements** crossing the 17:00 UTC business-date boundary within 8 to 12 minutes.
- **10 benign 1-cent FX display rounding differences** that sit inside the 2-cent policy tolerance.

## What This Cannot Measure

This repository proves structural ledger-cancellation blindness, deterministic attribution mechanics, and resolution-floor arithmetic offline. It cannot establish four things that require live production banking feeds ([ADR-005](docs/adr/ADR-005-measurement-boundary-and-unobserved-legs.md)):

1. **True production defect prevalence:** The fixture injects a 5.0% fault rate to exercise all six fault classes; production payment switches typically run at 0.05% to 0.20% exception rates.
2. **Cross-hop NTP clock skew:** Fixture timestamps assume synchronized UTC clocks across channel, gateway, and core banking servers.
3. **Correspondent bank FX fee schedules:** Intermediary wire deductions (`OUR`/`SHA`/`BEN`) require live correspondent rate tables.
4. **Live Oracle and SQL Server query optimizer latency:** Executing these views on 10M+ daily rows requires partitioned indexes and live execution plans on the target RDBMS.

## Layout, Exit Codes, and Reproduction

```text
payment-recon-forensics/
├── config/recon_policy.json        # Operational thresholds, rail windows, prevalence grid
├── data/fixtures/                  # Committed seed-42 1,200-payment multi-rail batch
├── sql/                            # ANSI SQL schema, EOD baseline view, leg forensics view
├── src/payment_recon_forensics/    # Core engine, prevalence gate, Oracle/SQL Server adapter, CLI
├── experiments/run_all.py          # Four deterministic experiments -> docs/experiments/*.json
├── tests/                          # 72 property-named tests (98.3% line coverage)
├── tools/                          # Offline test runner, linter, receipts & hygiene checkers
└── docs/                           # ADRs, charts, replay GIF/MP4, metrics.json, index.html
```

### CLI Exit Codes

| Exit Code | Meaning | Distinction |
| :---: | :--- | :--- |
| `0` | Clean batch (zero faults detected) or utility succeeded | Tool answered yes |
| `2` | Reconciliation faults detected (`--allow-faults` overrides to `0`) | Tool answered no |
| `1` | Policy, fixture, SQL dialect, or runtime validation error | Tool failed to answer |

### Make Targets

- `make audit`: Run the baseline vs. forensics comparison on `data/fixtures/payment_batch_seed42.json`.
- `make hygiene`: Enforce zero em dashes, zero AI trailers, zero forbidden filenames, and valid CI YAML.
- `make lint`: Enforce AST syntax and `<= 100` character line limits across all Python modules.
- `make test`: Run all 72 tests with stdlib AST line coverage (`junit.xml` + `coverage.json`).
- `make experiments`: Re-run all four deterministic experiments into `docs/experiments/`.
- `make receipts`: Re-collect `docs/metrics.json` and verify every anchored phrase directly against `README.md` (matching short contextual phrases rather than bare digits so stale surrounding prose fails the build).
- `make verify`: Run `hygiene`, `lint`, `test`, and `receipts` end to end with zero network access.

## Tech Stack and Architecture Decisions

| Technology | Role in This Project | Why Chosen Here |
| :--- | :--- | :--- |
| Python 3.11+ (stdlib) | Core forensics engine, CLI, prevalence math, test/coverage harness | Zero external runtime dependencies guarantees deterministic offline reproduction |
| SQLite 3 + ANSI SQL | Three-layer banking schema, EOD baseline view, per-leg forensics view | Runs in-process with real SQL window/aggregation semantics without RDBMS containers |
| Oracle / SQL Server Adapter | Offline SQL dialect translator (`CREATE OR REPLACE` / `CREATE OR ALTER`) | Maps ANSI views to bank deployment targets while validating inputs before driver import |
| Matplotlib + Pillow + FFmpeg | Charts, 1280x640 social preview, real-stdout replay GIF/MP4 | Reproducible visual evidence generated directly from committed experiment JSONs |
| Static HTML/CSS/JS (`docs/index.html`) | Zero-CDN interactive GitHub Pages audit explorer | Lets reviewers filter all 60 faults and inspect prevalence curves in-browser |

### Architecture Decision Records

1. [ADR-001: SQLite 3 In-Process Core Over Live Oracle or SQL Server Containers](docs/adr/ADR-001-sqlite-core-over-live-rdbms.md)
2. [ADR-002: Deterministic Six-Class Fault Taxonomy and Idempotent Retry Filtering](docs/adr/ADR-002-deterministic-six-class-fault-taxonomy.md)
3. [ADR-003: Resolution-Floor Pricing and Prevalence-Adjusted Auto-Block Gates](docs/adr/ADR-003-resolution-floor-and-prevalence-pricing.md)
4. [ADR-004: Offline Oracle and SQL Server Dialect Wire Adapter Contract](docs/adr/ADR-004-sql-dialect-wire-adapter-contract.md)
5. [ADR-005: Measurement Boundary and Claims That Require Live Production Feeds](docs/adr/ADR-005-measurement-boundary-and-unobserved-legs.md)

## The Pivot and Future Work

**Intentionally out of scope (The Pivot):** Automated ledger reversal posting. Posting compensating journal entries automatically is withheld until a 30-day shadow-mode deployment accumulates at least **58,907 clean transactions** at zero false positives (the exact threshold required by ADR-003 at `0.10%` prevalence).

**Next steps for v2 (and the first metric to watch):**
- Stream live read-only Kafka/CDC settlement events from channel, gateway, and core banking topics into windowed leg joins.
- Integrate correspondent bank FX fee tables (`OUR`/`SHA`/`BEN`) to separate expected intermediary deductions from true `fee_rounding_drift`.
- Add NTP clock-skew telemetry per settlement hop so `cutoff_grace_minutes` adapts dynamically by rail.
- **First metric to watch in shadow mode:** observed false-positive rate per 10,000 clean payments by rail, tracked against the `0.088%` offline resolution floor.
