# Changelog

All notable milestones in `payment-recon-forensics` are documented here.

## [v1.0.0] - 2026-12-28
- Completed full inverted-pyramid `README.md` with pure-HTML hero banner, Shields.io status badges, uncomfortable numbers upfront, five ADRs, and machine-checked receipt anchors.
- Added committed visual evidence (`docs/banner.svg`, `docs/architecture.svg`, `assets/social-preview.png`, matplotlib charts, real-stdout replay GIF/MP4, and zero-CDN `docs/index.html` GitHub Pages explorer).
- Passed all four Forensics Panel audit personas with zero FAILs and verified `make verify` from a fresh local clone with zero network access.

## [v0.3.0] - 2026-12-28
- Added `tools/collect_metrics.py`, `tools/check_numbers.py` (direct README anchor-phrase verification), and `tools/check_repo_hygiene.py`.
- Added cross-version GitHub Actions workflow (`.github/workflows/ci.yml`) covering Python 3.11, 3.12, and 3.13 against committed `docs/metrics.json`.

## [v0.2.0] - 2026-12-28
- Added 72 property-named unit and regression tests achieving 98.3% line coverage via stdlib `unittest` + AST `trace`.
- Pinned the `DUPLICATE_IGNORED` idempotent retry bug fix and the validation-before-optional-import invariant.
- Added four deterministic experiments (`experiments/run_all.py`) writing JSON receipts to `docs/experiments/`.

## [v0.1.0] - 2026-12-28
- Built the three-layer ANSI SQL schema and views (`sql/01_schema.sql`, `sql/02_aggregate_baseline.sql`, `sql/03_leg_forensics_views.sql`).
- Implemented the deterministic six-class forensics engine, paired net-zero cancellation matcher, resolution-floor/prevalence calculator, offline Oracle/SQL Server dialect adapter, CLI, and seeded 1,200-payment multi-rail fixture.
