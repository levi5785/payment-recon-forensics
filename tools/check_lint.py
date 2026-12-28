"""Offline AST syntax, trailing-whitespace, and line-length linter.

Enforces <= 100 character lines across src/, tests/, experiments/, and tools/
(excluding embedded SVG/HTML template strings in tools/render_evidence.py).
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET_DIRS = ("src", "tests", "experiments", "tools")
MAX_LINE_LENGTH = 100
EXEMPT_LONG_LINE_FILES = {"tools/render_evidence.py"}


def main() -> int:
    errors: list[str] = []
    checked = 0

    for rel_dir in TARGET_DIRS:
        base = ROOT / rel_dir
        if not base.is_dir():
            continue
        for py_file in sorted(base.rglob("*.py")):
            checked += 1
            rel_path = py_file.relative_to(ROOT).as_posix()
            text = py_file.read_text(encoding="utf-8")
            try:
                ast.parse(text, filename=rel_path)
            except SyntaxError as exc:
                errors.append(f"{rel_path}:{exc.lineno}: SyntaxError: {exc.msg}")
                continue

            for lineno, line in enumerate(text.splitlines(), start=1):
                if line.endswith(" ") or line.endswith("\t"):
                    errors.append(f"{rel_path}:{lineno}: trailing whitespace")
                if rel_path not in EXEMPT_LONG_LINE_FILES and len(line) > MAX_LINE_LENGTH:
                    errors.append(
                        f"{rel_path}:{lineno}: line length {len(line)} > {MAX_LINE_LENGTH}"
                    )

    if errors:
        for err in errors:
            print(f"LINT FAIL: {err}", file=sys.stderr)
        return 1

    print(f"Lint OK: {checked} Python files checked (max line length {MAX_LINE_LENGTH}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
