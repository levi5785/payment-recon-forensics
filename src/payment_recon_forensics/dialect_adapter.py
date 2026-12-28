"""Offline SQL dialect wire adapter for Oracle and SQL Server deployments.

Translates the repository's ANSI SQL reconciliation views into target RDBMS
dialects without requiring live database drivers, and enforces input validation
before any optional driver import is attempted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SUPPORTED_DIALECTS: frozenset[str] = frozenset({"sqlite", "oracle", "sqlserver"})


class DialectError(ValueError):
    """Raised when an unsupported target SQL dialect or empty SQL input is given."""


@dataclass(frozen=True)
class DialectTranslation:
    """Translated SQL text and wire-contract metadata for a target RDBMS."""

    dialect: str
    sql_text: str
    driver_module: str
    rewrite_count: int


def translate_sql_for_dialect(sql_text: str, dialect: str) -> DialectTranslation:
    """Translate ANSI/SQLite view SQL into Oracle or SQL Server syntax offline."""
    normalized = dialect.strip().lower()
    if normalized not in SUPPORTED_DIALECTS:
        raise DialectError(
            f"Unsupported SQL dialect '{dialect}'. Expected one of: "
            f"{', '.join(sorted(SUPPORTED_DIALECTS))}"
        )
    if not sql_text or not sql_text.strip():
        raise DialectError("sql_text must be a non-empty SQL string")

    if normalized == "sqlite":
        return DialectTranslation(
            dialect="sqlite",
            sql_text=sql_text,
            driver_module="sqlite3",
            rewrite_count=0,
        )

    translated = sql_text
    rewrites = 0

    if normalized == "oracle":
        patterns = [
            (r"\bDROP VIEW IF EXISTS\s+(\w+);", ""),
            (r"\bCREATE VIEW\b", "CREATE OR REPLACE VIEW"),
            (r"\bTEXT\b", "VARCHAR2(128)"),
            (r"\bINTEGER\b", "NUMBER(18, 0)"),
        ]
        driver = "oracledb"
    else:
        patterns = [
            (r"\bCREATE VIEW\b", "CREATE OR ALTER VIEW"),
            (r"\bTEXT\b", "NVARCHAR(128)"),
            (r"\bINTEGER\b", "BIGINT"),
        ]
        driver = "pyodbc"

    for pattern, replacement in patterns:
        updated, count = re.subn(pattern, replacement, translated)
        translated = updated
        rewrites += count

    return DialectTranslation(
        dialect=normalized,
        sql_text=translated.strip() + "\n",
        driver_module=driver,
        rewrite_count=rewrites,
    )


def verify_optional_driver(dialect: str, dsn: str) -> dict[str, str]:
    """Validate connection parameters first, then probe the optional RDBMS driver.

    Validating dialect and DSN before importing optional drivers ensures callers
    receive deterministic configuration errors even when drivers are absent.
    """
    normalized = dialect.strip().lower()
    if normalized not in SUPPORTED_DIALECTS:
        raise DialectError(f"Unsupported SQL dialect '{dialect}'")
    if not dsn or not dsn.strip():
        raise DialectError("dsn must be a non-empty connection string")

    module_map = {
        "sqlite": "sqlite3",
        "oracle": "oracledb",
        "sqlserver": "pyodbc",
    }
    driver_name = module_map[normalized]
    try:
        __import__(driver_name)
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            f"Optional driver '{driver_name}' is not installed in this offline environment."
        ) from exc

    return {"dialect": normalized, "driver": driver_name, "status": "driver_available"}
