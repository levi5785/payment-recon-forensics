# ADR-001: SQLite 3 In-Process Core Over Live Oracle or SQL Server Containers

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Enterprise payment reconciliation runs against Oracle Database and Microsoft SQL Server in production banking environments. However, requiring reviewers or CI runners to pull multi-gigabyte proprietary RDBMS containers, accept vendor licenses, or provision database credentials breaks single-command offline reproducibility.

## Decision

Execute the three-layer reconciliation schema (`sql/01_schema.sql`), the aggregate end-of-day baseline (`sql/02_aggregate_baseline.sql`), and the per-payment leg forensics view (`sql/03_leg_forensics_views.sql`) against Python's built-in SQLite 3 engine using portable ANSI SQL. Isolate Oracle and SQL Server syntax differences inside the offline dialect wire adapter (`src/payment_recon_forensics/dialect_adapter.py`).

## Boring Choice Rationale

SQLite 3 ships inside the Python standard library, requires zero external drivers or network calls, enforces `CHECK` constraints and indexes deterministically, and executes all 1,200 multi-rail payments across all three views in well under a second.

## Consequences

- **Positive:** `make verify` runs cleanly from a fresh clone with zero network access and zero container dependencies across Python 3.11, 3.12, and 3.13.
- **Negative:** Engine-specific query optimizer plans, Oracle `NUMBER` decimal precision quirks, and SQL Server snapshot isolation locks are not exercised locally. Those boundaries are recorded explicitly in ADR-005.
