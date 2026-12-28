"""Seeded deterministic multi-rail banking payment fixture generator.

Generates 1,200 realistic payment transactions across NEFT, RTGS, IMPS, and WIRE
(USD, AED, INR) totaling over $250K equivalent, including hard benign edge cases
(idempotent DUPLICATE_IGNORED gateway retries, slow legitimate NEFT batch
settlements across cutoff, and 1-cent tolerated FX rounding) alongside all six
injected fault classes.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from payment_recon_forensics.models import FaultClass

RAILS = ("NEFT", "RTGS", "IMPS", "WIRE")
CURRENCIES = ("USD", "AED", "INR")
RAIL_DEFAULT_CURRENCY = {
    "NEFT": "INR",
    "RTGS": "INR",
    "IMPS": "INR",
    "WIRE": "USD",
}


def _beneficiary_hash(seed_str: str) -> str:
    return hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:16]


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_payment_fixture(seed: int = 42, total_payments: int = 1200) -> dict:
    """Generate a deterministic three-layer banking payment batch fixture."""
    if total_payments < 120:
        raise ValueError("total_payments must be at least 120 to cover all fault classes")

    rng = random.Random(seed)
    base_date = datetime(2026, 6, 15, 10, 0, 0, tzinfo=timezone.utc)
    cutoff_dt = datetime(2026, 6, 15, 17, 0, 0, tzinfo=timezone.utc)

    channel_events: list[dict] = []
    gateway_events: list[dict] = []
    core_ledger: list[dict] = []

    # Fault budget: 60 total injected faults + 1,140 clean (including 42 hard benign cases).
    # 12 offsetting_reversal_pair (6 pairs), 12 cross_cutoff_leg_split,
    # 10 duplicate_retry_netting (5 pairs), 10 fee_rounding_drift (8 >=2c, 2 sub-threshold 1c),
    # 8 orphan_gateway_leg, 8 silent_beneficiary_swap.
    pay_idx = 0
    gw_seq = 0
    core_seq = 0

    def next_ids() -> tuple[str, str, str]:
        nonlocal pay_idx
        pay_idx += 1
        pid = f"PAY-{seed}-{pay_idx:05d}"
        cid = f"CUST-{(pay_idx % 340) + 1001:04d}"
        idem = f"IDEM-{seed}-{pay_idx:05d}"
        return pid, cid, idem

    def add_gw(
        pid: str,
        rail: str,
        curr: str,
        amt: int,
        fee: int,
        bdate: str,
        ts: str,
        idem: str,
        direction: str,
        status: str,
    ) -> None:
        nonlocal gw_seq
        gw_seq += 1
        gateway_events.append(
            {
                "event_id": f"GW-{gw_seq:06d}",
                "payment_id": pid,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": ts,
                "idempotency_key": idem,
                "direction": direction,
                "status": status,
            }
        )

    def add_core(
        pid: str,
        cid: str,
        bhash: str,
        rail: str,
        curr: str,
        signed_amt: int,
        fee: int,
        bdate: str,
        ts: str,
        entry_type: str,
        status: str,
    ) -> None:
        nonlocal core_seq
        core_seq += 1
        core_ledger.append(
            {
                "entry_id": f"CORE-{core_seq:06d}",
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bhash,
                "rail": rail,
                "currency": curr,
                "signed_amount_cents": signed_amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": ts,
                "entry_type": entry_type,
                "status": status,
            }
        )

    # 1. Six pairs (12 payments) of offsetting_reversal_pair (aggregate net diff == 0).
    for pair_idx in range(6):
        rail = RAILS[pair_idx % len(RAILS)]
        curr = "USD" if rail == "WIRE" else ("AED" if pair_idx % 2 == 0 else "INR")
        amt = rng.randint(15000, 95000)
        fee = 25
        ts_dt = base_date + timedelta(minutes=10 + pair_idx * 7)
        bdate = ts_dt.strftime("%Y-%m-%d")

        # Leg A: gateway reversed after timeout, core failed to reverse (gw=0, core=+amt).
        pid_a, cid_a, idem_a = next_ids()
        bh_a = _beneficiary_hash(f"ben-{pid_a}")
        channel_events.append(
            {
                "payment_id": pid_a,
                "customer_id": cid_a,
                "beneficiary_hash": bh_a,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem_a,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.OFFSETTING_REVERSAL_PAIR.value,
            }
        )
        add_gw(pid_a, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem_a, "DEBIT", "SETTLED")
        add_gw(
            pid_a,
            rail,
            curr,
            amt,
            0,
            bdate,
            _iso_utc(ts_dt + timedelta(minutes=2)),
            idem_a,
            "REVERSAL",
            "SETTLED",
        )
        add_core(
            pid_a, cid_a, bh_a, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED"
        )

        # Leg B: gateway settled normally, core posted an erroneous reversal (gw=+amt, core=0).
        pid_b, cid_b, idem_b = next_ids()
        bh_b = _beneficiary_hash(f"ben-{pid_b}")
        channel_events.append(
            {
                "payment_id": pid_b,
                "customer_id": cid_b,
                "beneficiary_hash": bh_b,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt + timedelta(minutes=1)),
                "idempotency_key": idem_b,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.OFFSETTING_REVERSAL_PAIR.value,
            }
        )
        add_gw(
            pid_b,
            rail,
            curr,
            amt,
            fee,
            bdate,
            _iso_utc(ts_dt + timedelta(minutes=1)),
            idem_b,
            "DEBIT",
            "SETTLED",
        )
        add_core(
            pid_b,
            cid_b,
            bh_b,
            rail,
            curr,
            amt,
            fee,
            bdate,
            _iso_utc(ts_dt + timedelta(minutes=1)),
            "DEBIT",
            "POSTED",
        )
        add_core(
            pid_b,
            cid_b,
            bh_b,
            rail,
            curr,
            -amt,
            0,
            bdate,
            _iso_utc(ts_dt + timedelta(minutes=3)),
            "REVERSAL",
            "POSTED",
        )

    # 2. 12 cross_cutoff_leg_split payments (lag 22 to 48 min across business dates).
    for idx in range(12):
        rail = RAILS[idx % len(RAILS)]
        curr = "USD" if rail == "WIRE" else ("AED" if idx % 3 == 0 else "INR")
        amt = rng.randint(12000, 88000)
        fee = 20
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        gw_dt = cutoff_dt - timedelta(minutes=5 + (idx % 6))
        core_dt = gw_dt + timedelta(minutes=22 + (idx * 2))
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": "2026-06-15",
                "timestamp_utc": _iso_utc(gw_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.CROSS_CUTOFF_LEG_SPLIT.value,
            }
        )
        add_gw(
            pid, rail, curr, amt, fee, "2026-06-15", _iso_utc(gw_dt), idem, "DEBIT", "SETTLED"
        )
        add_core(
            pid,
            cid,
            bh,
            rail,
            curr,
            amt,
            fee,
            "2026-06-16",
            _iso_utc(core_dt),
            "DEBIT",
            "POSTED",
        )

    # 3. Five pairs (10 payments) of duplicate_retry_netting (aggregate net diff == 0).
    for pair_idx in range(5):
        rail = RAILS[(pair_idx + 1) % len(RAILS)]
        curr = "USD" if rail == "WIRE" else "AED"
        amt = rng.randint(20000, 75000)
        fee = 30
        ts_dt = base_date + timedelta(minutes=90 + pair_idx * 9)
        bdate = ts_dt.strftime("%Y-%m-%d")

        # Leg A: core double-debited (+2*amt) while gateway settled once (+amt) -> diff = -amt.
        pid_a, cid_a, idem_a = next_ids()
        bh_a = _beneficiary_hash(f"ben-{pid_a}")
        channel_events.append(
            {
                "payment_id": pid_a,
                "customer_id": cid_a,
                "beneficiary_hash": bh_a,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem_a,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.DUPLICATE_RETRY_NETTING.value,
            }
        )
        add_gw(pid_a, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem_a, "DEBIT", "SETTLED")
        add_core(
            pid_a, cid_a, bh_a, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED"
        )
        add_core(
            pid_a,
            cid_a,
            bh_a,
            rail,
            curr,
            amt,
            0,
            bdate,
            _iso_utc(ts_dt + timedelta(seconds=45)),
            "DEBIT",
            "POSTED",
        )

        # Leg B: gateway settled (+amt), core missed posting (0) -> diff = +amt.
        pid_b, cid_b, idem_b = next_ids()
        bh_b = _beneficiary_hash(f"ben-{pid_b}")
        channel_events.append(
            {
                "payment_id": pid_b,
                "customer_id": cid_b,
                "beneficiary_hash": bh_b,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt + timedelta(minutes=2)),
                "idempotency_key": idem_b,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.DUPLICATE_RETRY_NETTING.value,
            }
        )
        add_gw(
            pid_b,
            rail,
            curr,
            amt,
            fee,
            bdate,
            _iso_utc(ts_dt + timedelta(minutes=2)),
            idem_b,
            "DEBIT",
            "SETTLED",
        )

    # 4. 10 fee_rounding_drift payments (8 with 2c-4c drift, 2 with 1c sub-threshold drift).
    for idx in range(10):
        rail = "WIRE" if idx % 2 == 0 else "NEFT"
        curr = "USD" if rail == "WIRE" else "AED"
        amt = rng.randint(10000, 60000)
        fee = 35
        drift = 1 if idx < 2 else (2 + (idx % 3))
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        ts_dt = base_date + timedelta(minutes=160 + idx * 5)
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.FEE_ROUNDING_DRIFT.value,
            }
        )
        add_gw(
            pid, rail, curr, amt, fee + drift, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED"
        )
        add_core(
            pid, cid, bh, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED"
        )

    # 5. 8 orphan_gateway_leg payments (non-zero aggregate diff visible to baseline).
    for idx in range(8):
        rail = "RTGS" if idx < 4 else "WIRE"
        curr = "USD" if rail == "WIRE" else "INR"
        amt = rng.randint(25000, 70000)
        fee = 40
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        ts_dt = base_date + timedelta(minutes=220 + idx * 4)
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.ORPHAN_GATEWAY_LEG.value,
            }
        )
        add_gw(pid, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED")

    # 6. 8 silent_beneficiary_swap payments ($0.00 aggregate diff AND $0.00 leg diff).
    for idx in range(8):
        rail = RAILS[idx % len(RAILS)]
        curr = "USD" if rail == "WIRE" else "AED"
        amt = rng.randint(30000, 90000)
        fee = 25
        pid, cid, idem = next_ids()
        bh_auth = _beneficiary_hash(f"ben-auth-{pid}")
        bh_wrong = _beneficiary_hash(f"ben-wrong-{pid}")
        ts_dt = base_date + timedelta(minutes=270 + idx * 6)
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh_auth,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.SILENT_BENEFICIARY_SWAP.value,
            }
        )
        add_gw(pid, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED")
        add_core(
            pid,
            cid,
            bh_wrong,
            rail,
            curr,
            amt,
            fee,
            bdate,
            _iso_utc(ts_dt),
            "DEBIT",
            "POSTED",
        )

    # 7. Hard benign edge cases (42 payments):
    #    - 18 idempotent gateway retries (DUPLICATE_IGNORED status alongside SETTLED)
    #    - 14 slow legitimate NEFT batch settlements crossing midnight/cutoff within 8-12m grace
    #    - 10 benign 1-cent FX display rounding within tolerance
    for idx in range(18):
        rail = RAILS[idx % len(RAILS)]
        curr = "USD" if rail == "WIRE" else "INR"
        amt = rng.randint(5000, 45000)
        fee = 15
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        ts_dt = base_date + timedelta(minutes=30 + idx * 3)
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.CLEAN.value,
            }
        )
        add_gw(pid, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED")
        add_gw(
            pid,
            rail,
            curr,
            amt,
            fee,
            bdate,
            _iso_utc(ts_dt + timedelta(seconds=12)),
            idem,
            "DEBIT",
            "DUPLICATE_IGNORED",
        )
        add_core(pid, cid, bh, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED")

    for idx in range(14):
        rail = "NEFT"
        curr = "INR"
        amt = rng.randint(8000, 42000)
        fee = 10
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        gw_dt = cutoff_dt - timedelta(minutes=4)
        core_dt = gw_dt + timedelta(minutes=8 + (idx % 5))  # 8 to 12 minutes (inside 15m grace)
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": "2026-06-15",
                "timestamp_utc": _iso_utc(gw_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.CLEAN.value,
            }
        )
        add_gw(
            pid, rail, curr, amt, fee, "2026-06-15", _iso_utc(gw_dt), idem, "DEBIT", "SETTLED"
        )
        add_core(
            pid,
            cid,
            bh,
            rail,
            curr,
            amt,
            fee,
            "2026-06-16",
            _iso_utc(core_dt),
            "DEBIT",
            "POSTED",
        )

    for idx in range(10):
        rail = "WIRE"
        curr = "USD"
        amt = rng.randint(10000, 40000)
        fee = 25
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        ts_dt = base_date + timedelta(minutes=330 + idx * 2)
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.CLEAN.value,
            }
        )
        add_gw(pid, rail, curr, amt, fee + 1, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED")
        add_core(pid, cid, bh, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED")

    # 8. Remaining standard clean settled payments up to total_payments.
    while pay_idx < total_payments:
        rail = RAILS[pay_idx % len(RAILS)]
        curr = RAIL_DEFAULT_CURRENCY[rail] if pay_idx % 3 != 0 else "AED"
        amt = rng.randint(4000, 48000)
        fee = 15 if rail in ("NEFT", "IMPS") else 30
        pid, cid, idem = next_ids()
        bh = _beneficiary_hash(f"ben-{pid}")
        ts_dt = base_date + timedelta(minutes=rng.randint(0, 390))
        bdate = ts_dt.strftime("%Y-%m-%d")
        channel_events.append(
            {
                "payment_id": pid,
                "customer_id": cid,
                "beneficiary_hash": bh,
                "rail": rail,
                "currency": curr,
                "amount_cents": amt,
                "fee_cents": fee,
                "business_date": bdate,
                "timestamp_utc": _iso_utc(ts_dt),
                "idempotency_key": idem,
                "status": "AUTHORIZED",
                "ground_truth_fault": FaultClass.CLEAN.value,
            }
        )
        add_gw(pid, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), idem, "DEBIT", "SETTLED")
        add_core(pid, cid, bh, rail, curr, amt, fee, bdate, _iso_utc(ts_dt), "DEBIT", "POSTED")

    return {
        "metadata": {
            "seed": seed,
            "total_payments": total_payments,
            "hard_benign_cases": 42,
            "injected_faults": 60,
            "schema_version": "1.0.0",
        },
        "channel_events": channel_events,
        "gateway_events": gateway_events,
        "core_ledger": core_ledger,
    }


def write_fixture(path: str | Path, seed: int = 42, total_payments: int = 1200) -> dict:
    """Generate and persist a deterministic payment batch fixture to disk."""
    fixture = generate_payment_fixture(seed=seed, total_payments=total_payments)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(fixture, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return fixture
