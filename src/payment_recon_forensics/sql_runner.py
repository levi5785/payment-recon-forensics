"""SQLite execution layer for three-layer banking payment reconciliation views.

Loads the committed ANSI SQL files from sql/, ingests deterministic fixture
batches, and materializes both the aggregate baseline and leg-forensics views.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from payment_recon_forensics.models import AggregateRow, PaymentLegRecord

DEFAULT_SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


class FixtureError(ValueError):
    """Raised when a payment batch fixture is missing required tables or fields."""


def load_fixture_json(path: str | Path) -> dict:
    """Read and validate the top-level structure of a payment batch JSON fixture."""
    fixture_path = Path(path)
    if not fixture_path.is_file():
        raise FixtureError(f"Fixture file not found: {fixture_path}")
    try:
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FixtureError(f"Invalid JSON in fixture {fixture_path}: {exc}") from exc

    required = {"channel_events", "gateway_events", "core_ledger"}
    if not isinstance(payload, dict) or not required.issubset(payload.keys()):
        raise FixtureError(
            "Fixture JSON must contain channel_events, gateway_events, and core_ledger"
        )
    return payload


def build_sqlite_database(
    fixture: dict,
    sql_dir: Path | None = None,
    db_path: str = ":memory:",
) -> sqlite3.Connection:
    """Create a SQLite database from sql/*.sql and populate all three payment layers."""
    target_sql_dir = sql_dir or DEFAULT_SQL_DIR
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    for sql_name in (
        "01_schema.sql",
        "02_aggregate_baseline.sql",
        "03_leg_forensics_views.sql",
    ):
        script_path = target_sql_dir / sql_name
        if not script_path.is_file():
            conn.close()
            raise FileNotFoundError(f"Missing required SQL script: {script_path}")
        conn.executescript(script_path.read_text(encoding="utf-8"))

    conn.executemany(
        """
        INSERT INTO channel_events (
            payment_id, customer_id, beneficiary_hash, rail, currency,
            amount_cents, fee_cents, business_date, timestamp_utc,
            idempotency_key, status, ground_truth_fault
        ) VALUES (
            :payment_id, :customer_id, :beneficiary_hash, :rail, :currency,
            :amount_cents, :fee_cents, :business_date, :timestamp_utc,
            :idempotency_key, :status, :ground_truth_fault
        )
        """,
        fixture["channel_events"],
    )
    conn.executemany(
        """
        INSERT INTO gateway_events (
            event_id, payment_id, rail, currency, amount_cents, fee_cents,
            business_date, timestamp_utc, idempotency_key, direction, status
        ) VALUES (
            :event_id, :payment_id, :rail, :currency, :amount_cents, :fee_cents,
            :business_date, :timestamp_utc, :idempotency_key, :direction, :status
        )
        """,
        fixture["gateway_events"],
    )
    conn.executemany(
        """
        INSERT INTO core_ledger (
            entry_id, payment_id, customer_id, beneficiary_hash, rail, currency,
            signed_amount_cents, fee_cents, business_date, timestamp_utc,
            entry_type, status
        ) VALUES (
            :entry_id, :payment_id, :customer_id, :beneficiary_hash, :rail, :currency,
            :signed_amount_cents, :fee_cents, :business_date, :timestamp_utc,
            :entry_type, :status
        )
        """,
        fixture["core_ledger"],
    )
    conn.commit()
    return conn


def query_aggregate_baseline(conn: sqlite3.Connection) -> tuple[AggregateRow, ...]:
    """Query the traditional end-of-day aggregate SQL balance view."""
    rows = conn.execute(
        """
        SELECT currency, rail, gateway_net_cents, core_net_cents,
               net_diff_cents, gateway_settled_count, core_posted_count
        FROM v_aggregate_eod_baseline
        ORDER BY currency, rail
        """
    ).fetchall()
    return tuple(
        AggregateRow(
            currency=row["currency"],
            rail=row["rail"],
            gateway_net_cents=int(row["gateway_net_cents"]),
            core_net_cents=int(row["core_net_cents"]),
            net_diff_cents=int(row["net_diff_cents"]),
            gateway_settled_count=int(row["gateway_settled_count"]),
            core_posted_count=int(row["core_posted_count"]),
        )
        for row in rows
    )


def query_payment_legs(conn: sqlite3.Connection) -> tuple[PaymentLegRecord, ...]:
    """Query the joined per-payment leg forensics view."""
    rows = conn.execute("SELECT * FROM v_payment_leg_summary ORDER BY payment_id").fetchall()
    return tuple(
        PaymentLegRecord(
            payment_id=row["payment_id"],
            customer_id=row["customer_id"],
            channel_beneficiary_hash=row["channel_beneficiary_hash"],
            core_beneficiary_hash=row["core_beneficiary_hash"],
            rail=row["rail"],
            currency=row["currency"],
            authorized_amount_cents=int(row["authorized_amount_cents"]),
            authorized_fee_cents=int(row["authorized_fee_cents"]),
            channel_business_date=row["channel_business_date"],
            channel_ts=row["channel_ts"],
            channel_status=row["channel_status"],
            ground_truth_fault=row["ground_truth_fault"],
            gw_active_events=int(row["gw_active_events"]),
            gw_debit_count=int(row["gw_debit_count"]),
            gw_reversal_count=int(row["gw_reversal_count"]),
            gw_net_cents=int(row["gw_net_cents"]),
            gw_fee_cents=int(row["gw_fee_cents"]),
            gw_min_date=row["gw_min_date"],
            gw_max_date=row["gw_max_date"],
            gw_last_ts=row["gw_last_ts"],
            core_active_entries=int(row["core_active_entries"]),
            core_debit_count=int(row["core_debit_count"]),
            core_reversal_count=int(row["core_reversal_count"]),
            core_net_cents=int(row["core_net_cents"]),
            core_fee_cents=int(row["core_fee_cents"]),
            core_min_date=row["core_min_date"],
            core_max_date=row["core_max_date"],
            core_last_ts=row["core_last_ts"],
        )
        for row in rows
    )
