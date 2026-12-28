#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${ROOT_DIR}/src"

FIXTURE="${1:-${ROOT_DIR}/data/fixtures/payment_batch_seed42.json}"
POLICY="${2:-${ROOT_DIR}/config/recon_policy.json}"

python3 -m payment_recon_forensics.cli audit \
  --fixture "${FIXTURE}" \
  --policy "${POLICY}"
