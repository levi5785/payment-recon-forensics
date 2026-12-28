"""Property tests for offline Oracle and SQL Server SQL dialect translation."""

from __future__ import annotations

import builtins
import unittest
from pathlib import Path
from unittest.mock import patch

from payment_recon_forensics.dialect_adapter import (
    DialectError,
    translate_sql_for_dialect,
    verify_optional_driver,
)

ROOT = Path(__file__).resolve().parents[1]
VIEW_SQL = (ROOT / "sql" / "03_leg_forensics_views.sql").read_text(encoding="utf-8")
SCHEMA_SQL = (ROOT / "sql" / "01_schema.sql").read_text(encoding="utf-8")


class TestDialectAdapter(unittest.TestCase):
    def test_sqlite_dialect_returns_unmodified_sql_with_zero_rewrites(self) -> None:
        res = translate_sql_for_dialect(VIEW_SQL, "sqlite")
        self.assertEqual(res.dialect, "sqlite")
        self.assertEqual(res.driver_module, "sqlite3")
        self.assertEqual(res.rewrite_count, 0)
        self.assertEqual(res.sql_text, VIEW_SQL)

    def test_oracle_dialect_rewrites_view_creation_and_column_types(self) -> None:
        res = translate_sql_for_dialect(SCHEMA_SQL + "\n" + VIEW_SQL, "oracle")
        self.assertEqual(res.dialect, "oracle")
        self.assertEqual(res.driver_module, "oracledb")
        self.assertIn("CREATE OR REPLACE VIEW", res.sql_text)
        self.assertIn("VARCHAR2(128)", res.sql_text)
        self.assertIn("NUMBER(18, 0)", res.sql_text)
        self.assertGreater(res.rewrite_count, 5)

    def test_sqlserver_dialect_rewrites_view_creation_and_column_types(self) -> None:
        res = translate_sql_for_dialect(SCHEMA_SQL + "\n" + VIEW_SQL, "sqlserver")
        self.assertEqual(res.dialect, "sqlserver")
        self.assertEqual(res.driver_module, "pyodbc")
        self.assertIn("CREATE OR ALTER VIEW", res.sql_text)
        self.assertIn("NVARCHAR(128)", res.sql_text)
        self.assertIn("BIGINT", res.sql_text)
        self.assertGreater(res.rewrite_count, 5)

    def test_unsupported_dialect_is_rejected_before_translation(self) -> None:
        with self.assertRaises(DialectError):
            translate_sql_for_dialect(VIEW_SQL, "mysql")

    def test_empty_sql_input_is_rejected_before_translation(self) -> None:
        with self.assertRaises(DialectError):
            translate_sql_for_dialect("   ", "oracle")

    def test_dialect_is_validated_before_optional_driver_import_is_attempted(self) -> None:
        real_import = builtins.__import__

        def refuse_drivers(name: str, *args, **kwargs):
            if name in ("oracledb", "pyodbc"):
                raise AssertionError(f"Should not import {name} before validating inputs")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=refuse_drivers):
            with self.assertRaises(DialectError):
                verify_optional_driver("invalid_db", "dsn://test")
            with self.assertRaises(DialectError):
                verify_optional_driver("oracle", "   ")

    def test_missing_optional_oracle_driver_raises_clear_runtime_error(self) -> None:
        real_import = builtins.__import__

        def missing_oracle(name: str, *args, **kwargs):
            if name == "oracledb":
                raise ModuleNotFoundError("No module named 'oracledb'")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=missing_oracle):
            with self.assertRaises(RuntimeError):
                verify_optional_driver("oracle", "oracle://prod-recon")

    def test_sqlite_driver_is_always_available_offline(self) -> None:
        status = verify_optional_driver("sqlite", ":memory:")
        self.assertEqual(status["driver"], "sqlite3")
        self.assertEqual(status["status"], "driver_available")


if __name__ == "__main__":
    unittest.main()
