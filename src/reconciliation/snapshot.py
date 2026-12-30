"""Build a point-in-time view using source time, never processing time."""

import json
import sqlite3

from src.config import Rules
from src.ingestion.validation import ALIASES, SOURCES, normalize

TIMES = {"orders": "created_at", "tracking": "occurred_at", "invoices": "issued_at"}


def visible(row: dict, source: str, cutoff: str) -> bool:
    return row[TIMES[source]] <= cutoff and row.get("received_at", cutoff) <= cutoff


def load(db: sqlite3.Connection, rules: Rules, cutoff: str) -> dict:
    batches = [dict(r) for r in db.execute(
        "SELECT * FROM ingestion_batches WHERE received_at<=? ORDER BY batch_id", (cutoff,))]
    shipments, accepted = {}, {}
    counts = {}
    for source, (table, key, _) in SOURCES.items():
        counts[source] = 0
        for record in db.execute(
            f"SELECT t.* FROM {table} t JOIN raw_records r USING(raw_id) "
            "JOIN ingestion_batches b USING(batch_id) WHERE b.received_at<=? "
            f"ORDER BY t.{TIMES[source]}, t.{key}", (cutoff,)
        ):
            row = dict(record)
            if not visible(row, source, cutoff):
                continue
            counts[source] += 1
            accepted[source, row[key]] = row
            group = shipments.setdefault(row["order_id"], dict(order=None, tracking=[], invoices=[], collisions=[]))
            if source == "orders":
                if (row["cancelled_at"] or "") > cutoff:
                    row.update(order_status="Active", cancelled_at=None)
                group["order"] = row
            else:
                group[source].append(row)

    quarantine = []
    for q in db.execute("""
        SELECT q.*, r.source, r.source_record_id, r.original_payload, b.received_at
        FROM quarantine q LEFT JOIN raw_records r USING(raw_id)
        JOIN ingestion_batches b ON b.batch_id=coalesce(q.failed_batch_id,r.batch_id)
        WHERE b.received_at<=? AND q.status='OPEN' ORDER BY q.quarantine_id""", (cutoff,)):
        payload = json.loads(q["original_payload"]) if q["raw_id"] else None
        codes = {str(v).strip().upper() for k, v in (payload.items() if isinstance(payload, dict) else [])
                 if ALIASES.get(k, k) == "carrier_code"}
        carrier = next(iter(codes)) if len(codes) == 1 and codes <= rules.carriers.keys() else None
        quarantine.append(dict(id=q["quarantine_id"], carrier_code=carrier, file=bool(q["failed_batch_id"])))
        if q["code"] == "ID_CONFLICT":
            source = q["source"]
            prior = accepted.get((source, q["source_record_id"]))
            if not prior:
                continue
            conflicting = normalize(source, payload, q["received_at"], rules)
            if visible(conflicting, source, cutoff):
                terminal = source == "tracking" and "Delivered" in (prior["status"], conflicting["status"])
                shipments[prior["order_id"]]["collisions"].append(dict(
                    source=source, record=q["source_record_id"], accepted=prior["raw_id"],
                    rejected=q["raw_id"], terminal=terminal, reason=q["reason"]))
    return dict(shipments=shipments, counts=counts, quarantine=quarantine,
                batches=[b["batch_id"] for b in batches])
