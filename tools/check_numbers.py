"""Machine checker verifying every anchored metric phrase directly in README.md.

Reads docs/metrics.json, normalizes wrapped whitespace in README.md so short
anchor phrases survive line breaks, verifies every metric directly against
README.md (never concatenating CHANGELOG or ADRs), and checks that all listed
companion documents exist on disk.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METRICS_PATH = ROOT / "docs" / "metrics.json"
README_PATH = ROOT / "README.md"


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _format_candidate(pattern: str, value: int | float) -> str:
    return pattern.format(value)


def main() -> int:
    if not METRICS_PATH.is_file():
        print(f"FAIL: Missing {METRICS_PATH}", file=sys.stderr)
        return 1
    if not README_PATH.is_file():
        print(f"FAIL: Missing {README_PATH}", file=sys.stderr)
        return 1

    payload = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
    metrics: dict = payload["metrics"]
    anchors: dict[str, list[str]] = payload["anchors"]
    checked_docs: list[str] = payload.get("checked_documents", [])

    readme_norm = _normalize_whitespace(README_PATH.read_text(encoding="utf-8"))
    failures: list[str] = []

    for doc_rel in checked_docs:
        doc_path = ROOT / doc_rel
        if not doc_path.is_file():
            failures.append(f"Listed companion document missing on disk: {doc_rel}")

    for key, val in metrics.items():
        patterns = anchors.get(key, [])
        if not patterns:
            failures.append(f"Metric '{key}' ({val}) has no anchor phrases defined")
            continue
        matched = False
        rendered_candidates = [_format_candidate(p, val) for p in patterns]
        for cand in rendered_candidates:
            if cand in readme_norm:
                matched = True
                break
        if not matched:
            failures.append(
                f"Metric '{key}'={val} not found in README.md using any anchor: "
                f"{rendered_candidates}"
            )

    if failures:
        for msg in failures:
            print(f"RECEIPTS FAIL: {msg}", file=sys.stderr)
        return 1

    print(
        f"Receipts OK: {len(metrics)}/{len(metrics)} anchored metrics verified in README.md "
        f"and {len(checked_docs)} companion documents present."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
