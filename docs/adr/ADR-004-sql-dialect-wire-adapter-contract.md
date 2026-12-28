# ADR-004: Offline Oracle and SQL Server Dialect Wire Adapter Contract

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Banking teams using Oracle (`oracledb`) or Microsoft SQL Server (`pyodbc`) need portable DDL and view definitions (`CREATE OR REPLACE VIEW` vs. `CREATE OR ALTER VIEW`, `VARCHAR2`/`NUMBER` vs. `NVARCHAR`/`BIGINT`) without coupling the core reconciliation engine to optional vendor database drivers that are absent in lightweight CI environments.

## Decision

Implement `src/payment_recon_forensics/dialect_adapter.py` as a pure-Python offline wire contract with two guarantees:
1. Deterministic ANSI-to-Oracle and ANSI-to-SQL-Server SQL translation via CLI (`recon-forensics translate-sql`).
2. **Validation before optional import:** `verify_optional_driver(dialect, dsn)` validates both the dialect name and non-empty DSN before attempting to import `oracledb` or `pyodbc`. This invariant is pinned in `tests/test_dialect_adapter.py` by monkeypatching `builtins.__import__`.

## Consequences

- **Positive:** Callers passing an invalid dialect or blank DSN receive a deterministic `DialectError` immediately, whether or not vendor drivers are installed.
- **Negative:** Generated Oracle and SQL Server DDL strings are verified syntactically offline but are not executed against live vendor engines inside CI.
