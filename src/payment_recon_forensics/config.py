"""Configuration loader and strict boundary validator for reconciliation policies.

Rejects invalid thresholds, negative tolerances, or out-of-range probabilities
before any database or classifier work starts.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

VALID_RAILS: frozenset[str] = frozenset({"NEFT", "RTGS", "IMPS", "WIRE"})


class PolicyError(ValueError):
    """Raised when a reconciliation policy file violates domain constraints."""


@dataclass(frozen=True)
class ReconPolicy:
    """Validated operational thresholds for payment reconciliation forensics."""

    policy_version: str
    aggregate_tolerance_cents: int
    fee_rounding_alert_cents: int
    cutoff_grace_minutes: int
    cutoff_hour_utc: int
    rail_settlement_windows_minutes: dict[str, int]
    ignore_terminal_statuses: tuple[str, ...]
    auto_block_min_precision: float
    confidence_level: float
    prevalence_grid: tuple[float, ...]


def validate_policy_dict(raw: dict) -> ReconPolicy:
    """Validate raw JSON policy dictionary and return a frozen ReconPolicy."""
    required = {
        "policy_version",
        "aggregate_tolerance_cents",
        "fee_rounding_alert_cents",
        "cutoff_grace_minutes",
        "cutoff_hour_utc",
        "rail_settlement_windows_minutes",
        "ignore_terminal_statuses",
        "auto_block_min_precision",
        "confidence_level",
        "prevalence_grid",
    }
    missing = sorted(required - set(raw.keys()))
    if missing:
        raise PolicyError(f"Missing required policy keys: {', '.join(missing)}")

    agg_tol = int(raw["aggregate_tolerance_cents"])
    fee_alert = int(raw["fee_rounding_alert_cents"])
    cutoff_grace = int(raw["cutoff_grace_minutes"])
    cutoff_hour = int(raw["cutoff_hour_utc"])
    min_prec = float(raw["auto_block_min_precision"])
    conf = float(raw["confidence_level"])

    if agg_tol < 0:
        raise PolicyError("aggregate_tolerance_cents must be non-negative")
    if fee_alert < 1:
        raise PolicyError("fee_rounding_alert_cents must be at least 1 cent")
    if cutoff_grace < 0 or cutoff_grace > 240:
        raise PolicyError("cutoff_grace_minutes must be between 0 and 240")
    if cutoff_hour < 0 or cutoff_hour > 23:
        raise PolicyError("cutoff_hour_utc must be between 0 and 23")
    if not (0.5 <= min_prec <= 1.0):
        raise PolicyError("auto_block_min_precision must be in [0.5, 1.0]")
    if not (0.5 <= conf < 1.0):
        raise PolicyError("confidence_level must be in [0.5, 1.0)")

    rail_windows_raw = raw["rail_settlement_windows_minutes"]
    if not isinstance(rail_windows_raw, dict):
        raise PolicyError("rail_settlement_windows_minutes must be an object")
    rail_windows: dict[str, int] = {}
    for rail, mins in rail_windows_raw.items():
        if rail not in VALID_RAILS:
            raise PolicyError(f"Unknown payment rail in policy: {rail}")
        val = int(mins)
        if val < 1:
            raise PolicyError(f"Settlement window for {rail} must be positive")
        rail_windows[rail] = val
    for required_rail in sorted(VALID_RAILS):
        if required_rail not in rail_windows:
            raise PolicyError(f"Missing settlement window for rail: {required_rail}")

    prevalence_raw = raw["prevalence_grid"]
    if not isinstance(prevalence_raw, list) or not prevalence_raw:
        raise PolicyError("prevalence_grid must be a non-empty list")
    prevalence_grid = tuple(float(p) for p in prevalence_raw)
    if any(p <= 0.0 or p >= 1.0 for p in prevalence_grid):
        raise PolicyError("All prevalence_grid entries must lie strictly in (0, 1)")

    ignored = tuple(str(s) for s in raw["ignore_terminal_statuses"])
    return ReconPolicy(
        policy_version=str(raw["policy_version"]),
        aggregate_tolerance_cents=agg_tol,
        fee_rounding_alert_cents=fee_alert,
        cutoff_grace_minutes=cutoff_grace,
        cutoff_hour_utc=cutoff_hour,
        rail_settlement_windows_minutes=rail_windows,
        ignore_terminal_statuses=ignored,
        auto_block_min_precision=min_prec,
        confidence_level=conf,
        prevalence_grid=prevalence_grid,
    )


def load_policy(path: str | Path) -> ReconPolicy:
    """Load and validate a reconciliation policy JSON file from disk."""
    policy_path = Path(path)
    if not policy_path.is_file():
        raise PolicyError(f"Policy file not found: {policy_path}")
    try:
        raw = json.loads(policy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PolicyError(f"Invalid JSON in policy file {policy_path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise PolicyError("Policy JSON root must be an object")
    return validate_policy_dict(raw)
