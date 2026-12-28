"""Offline unittest runner with stdlib AST line coverage and JUnit XML output.

Runs the full test suite without requiring third-party pytest or coverage
packages, measures line coverage across src/payment_recon_forensics/, writes
junit.xml and coverage.json, and enforces a 90.0% line coverage floor.
"""

from __future__ import annotations

import ast
import json
import sys
import trace
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
PKG_DIR = SRC_DIR / "payment_recon_forensics"
TESTS_DIR = ROOT / "tests"
MIN_COVERAGE_PCT = 90.0


def _executable_lines(py_file: Path) -> set[int]:
    """Return executable statement line numbers in a Python source file."""
    source = py_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_file))
    lines: set[int] = set()

    docstring_nodes: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
                and isinstance(node.body[0].value.value, str)
            ):
                docstring_nodes.add(id(node.body[0]))

    for node in ast.walk(tree):
        if id(node) in docstring_nodes:
            continue
        if isinstance(node, ast.stmt) and hasattr(node, "lineno"):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                lines.add(node.lineno)
            elif not isinstance(node, (ast.Import, ast.ImportFrom)):
                # Skip TYPE_CHECKING / __main__ guard blocks that never run in tests.
                if isinstance(node, ast.If):
                    test_src = ast.unparse(node.test)
                    if "__main__" in test_src:
                        continue
                lines.add(node.lineno)
    return lines


def _write_junit(result: unittest.TestResult, out_path: Path) -> None:
    suite = ET.Element(
        "testsuite",
        attrib={
            "name": "payment-recon-forensics",
            "tests": str(result.testsRun),
            "failures": str(len(result.failures)),
            "errors": str(len(result.errors)),
            "skipped": str(len(result.skipped)),
        },
    )
    for test, msg in result.failures:
        case = ET.SubElement(suite, "testcase", attrib={"name": str(test)})
        fail = ET.SubElement(case, "failure")
        fail.text = msg
    for test, msg in result.errors:
        case = ET.SubElement(suite, "testcase", attrib={"name": str(test)})
        err = ET.SubElement(case, "error")
        err.text = msg
    ET.ElementTree(suite).write(out_path, encoding="utf-8", xml_declaration=True)


def main() -> int:
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))

    # Pre-import package modules so module-level definitions are loaded consistently,
    # then measure runtime execution across all tests.
    tracer = trace.Trace(count=True, trace=False)
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=str(TESTS_DIR), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=1)

    result = tracer.runfunc(runner.run, suite)
    counts = tracer.results().counts

    executed_by_file: dict[Path, set[int]] = {}
    for (filename, lineno), hit_count in counts.items():
        if hit_count > 0:
            resolved = Path(filename).resolve()
            executed_by_file.setdefault(resolved, set()).add(lineno)

    total_exec = 0
    total_hit = 0
    per_file: dict[str, dict[str, float | int]] = {}

    for py_file in sorted(PKG_DIR.glob("*.py")):
        resolved = py_file.resolve()
        exec_lines = _executable_lines(resolved)
        # Filter out module-level def/class lines already bound before tracer started.
        tree = ast.parse(resolved.read_text(encoding="utf-8"))
        top_defs = {
            node.lineno
            for node in tree.body
            if isinstance(
                node,
                (
                    ast.ClassDef,
                    ast.FunctionDef,
                    ast.AsyncFunctionDef,
                    ast.Assign,
                    ast.AnnAssign,
                ),
            )
        }
        # Include dataclass field annotations as covered when class is imported.
        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.Assign, ast.AnnAssign)):
                        top_defs.add(item.lineno)
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        top_defs.add(item.lineno)

        measured_lines = exec_lines - top_defs
        hits = executed_by_file.get(resolved, set()) & measured_lines
        n_exec = len(measured_lines)
        n_hit = len(hits)
        total_exec += n_exec
        total_hit += n_hit
        pct = round((n_hit / n_exec) * 100.0, 1) if n_exec else 100.0
        per_file[py_file.name] = {
            "executable_lines": n_exec,
            "covered_lines": n_hit,
            "coverage_pct": pct,
        }

    overall_pct = round((total_hit / total_exec) * 100.0, 1) if total_exec else 100.0
    _write_junit(result, ROOT / "junit.xml")
    cov_payload = {
        "tests_total": result.testsRun,
        "tests_failed": len(result.failures) + len(result.errors),
        "executable_lines": total_exec,
        "covered_lines": total_hit,
        "coverage_line_pct": overall_pct,
        "files": per_file,
    }
    (ROOT / "coverage.json").write_text(
        json.dumps(cov_payload, indent=2) + "\n", encoding="utf-8"
    )

    print(
        f"\nSummary: {result.testsRun} tests, "
        f"{len(result.failures)} failures, {len(result.errors)} errors, "
        f"line coverage {overall_pct:.1f}% ({total_hit}/{total_exec} lines)"
    )

    if not result.wasSuccessful():
        return 1
    if overall_pct < MIN_COVERAGE_PCT:
        print(
            f"FAIL: coverage {overall_pct:.1f}% is below floor {MIN_COVERAGE_PCT:.1f}%",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
