"""Data models and fault taxonomy for payment reconciliation forensics.

Centralizes immutable domain records so the SQL loader, fault classifier,
fixture generator, and CLI renderer share one explicit schema contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class FaultClass(str, Enum):
    """Canonical fault classes distinguishable from three-layer payment legs."""

    CLEAN = "clean"
    OFFSETTING_REVERSAL_PAIR = "offsetting_reversal_pair"
    CROSS_CUTOFF_LEG_SPLIT = "cross_cutoff_leg_split"
    DUPLICATE_RETRY_NETTING = "duplicate_retry_netting"
    FEE_ROUNDING_DRIFT = "fee_rounding_drift"
    ORPHAN_GATEWAY_LEG = "orphan_gateway_leg"
    SILENT_BENEFICIARY_SWAP = "silent_beneficiary_swap"


NET_ZERO_FAULT_CLASSES: frozenset[FaultClass] = frozenset(
    {
        FaultClass.OFFSETTING_REVERSAL_PAIR,
        FaultClass.CROSS_CUTOFF_LEG_SPLIT,
        FaultClass.DUPLICATE_RETRY_NETTING,
        FaultClass.SILENT_BENEFICIARY_SWAP,
    }
)


@dataclass(frozen=True)
class AggregateRow:
    """One currency/rail row from the baseline end-of-day SQL balance view."""

    currency: str
    rail: str
    gateway_net_cents: int
    core_net_cents: int
    net_diff_cents: int
    gateway_settled_count: int
    core_posted_count: int


@dataclass(frozen=True)
class PaymentLegRecord:
    """Joined channel, gateway, and core ledger state for one payment_id."""

    payment_id: str
    customer_id: str
    channel_beneficiary_hash: str
    core_beneficiary_hash: str
    rail: str
    currency: str
    authorized_amount_cents: int
    authorized_fee_cents: int
    channel_business_date: str
    channel_ts: str
    channel_status: str
    ground_truth_fault: str
    gw_active_events: int
    gw_debit_count: int
    gw_reversal_count: int
    gw_net_cents: int
    gw_fee_cents: int
    gw_min_date: str
    gw_max_date: str
    gw_last_ts: str
    core_active_entries: int
    core_debit_count: int
    core_reversal_count: int
    core_net_cents: int
    core_fee_cents: int
    core_min_date: str
    core_max_date: str
    core_last_ts: str


@dataclass(frozen=True)
class FaultFinding:
    """Classified reconciliation finding for an individual payment leg."""

    payment_id: str
    customer_id: str
    rail: str
    currency: str
    predicted_fault: FaultClass
    ground_truth_fault: str
    amount_cents: int
    leg_diff_cents: int
    fee_diff_cents: int
    net_zero_masked: bool
    reason: str


@dataclass(frozen=True)
class AuditReport:
    """Full comparison between baseline aggregate SQL and leg-level forensics."""

    fixture_name: str
    total_payments: int
    total_volume_cents: int
    baseline_rows: tuple[AggregateRow, ...]
    baseline_flagged_buckets: int
    baseline_abs_diff_cents: int
    findings: tuple[FaultFinding, ...]
    true_fault_count: int
    detected_fault_count: int
    true_positive_count: int
    false_positive_count: int
    false_negative_count: int
    clean_count: int
    net_zero_true_faults: int
    net_zero_detected_faults: int
    exact_class_matches: int
    class_counts: dict[str, int]
    ground_truth_counts: dict[str, int]
