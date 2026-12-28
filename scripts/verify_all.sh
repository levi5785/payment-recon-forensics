#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

export PYTHONPATH="${ROOT_DIR}/src"

echo "[1/5] Checking repository hygiene..."
python3 tools/check_repo_hygiene.py

echo "[2/5] Running AST and line-length lint..."
python3 tools/check_lint.py

echo "[3/5] Running unittest suite with coverage..."
python3 tools/run_tests.py

echo "[4/5] Collecting metrics from committed experiments and test artifacts..."
python3 tools/collect_metrics.py --skip-tests

echo "[5/5] Verifying README anchor phrases..."
python3 tools/check_numbers.py

echo "All verification checks passed."
