"""Atomic active-state projection with retained cases and revision summaries."""

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from src.config import Rules
from src.incidents import refresh
from src.db import write
from src.ingestion.pipeline import BatchResult, ingest
from src.ingestion.validation import utc
from .exposure import evaluate
from .snapshot import load


def _upsert(db, table, key, data, preserve=()):
    columns = ",".join(data)
    changes = ",".join(f"{k}=excluded.{k}" for k in data if k != key and k not in preserve)
    db.execute(f"INSERT INTO {table} ({columns}) VALUES ({','.join('?' for _ in data)}) "
               f"ON CONFLICT({key}) DO UPDATE SET {changes}", tuple(data.values()))


def _persist(db, cases, impacts, now, revision):
    old = {row["exception_id"]: row for row in db.execute(
        "SELECT exception_id,detected_state,workflow_state FROM exceptions")}
    db.execute("UPDATE exceptions SET detected_state='CLEARED' WHERE detected_state='PRESENT'")
    db.execute("UPDATE financial_impacts SET active=0 WHERE active=1")
    for cid, case in cases.items():
        prior = old.get(cid)
        workflow = prior["workflow_state"] if prior else "OPEN"
        if prior and prior["detected_state"] == "CLEARED":
            db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (uuid4().hex, "exception", cid, "REOPEN", "system", workflow, "OPEN",
                        "Detection returned", now, json.dumps(dict(revision=revision, evidence=case["evidence"]))))
            workflow = "OPEN"
        data = dict(case, detected_state="PRESENT", workflow_state=workflow,
                    first_detected_at=now, last_seen_at=now)
        for field in ("facts", "evidence"):
            data[field + "_json"] = json.dumps(data.pop(field))
        _upsert(db, "exceptions", "exception_id", data, ("first_detected_at",))
    for key, impact in impacts.items():
        data = impact.copy()
        data["calculation_json"] = json.dumps(data.pop("calculation"))
        _upsert(db, "financial_impacts", "exposure_key", data)
        for cid in impact["calculation"]["associated"]:
            reason = "primary" if impact["primary_exception_id"] == cid else "shared SLA"
            db.execute("INSERT INTO exception_impacts VALUES (?,?,?) ON CONFLICT DO UPDATE "
                       "SET association_reason=excluded.association_reason", (cid, key, reason))


def reconcile(db: sqlite3.Connection, rules: Rules, as_of: datetime | None = None, *,
              join=False, trigger="Reconciliation") -> dict:
    """Recompute an isolated workspace, retaining the current workflow of ongoing cases."""
    cutoff = utc(as_of or rules.as_of)
    with write(db, join=join):
        config = db.execute("SELECT rules_json FROM config_version WHERE version=?", (rules.version,)).fetchone()
        if not config or json.loads(config[0]) != rules.model_dump(mode="json"):
            raise ValueError("Initialize this rule revision before reconciliation")
        snapshot = load(db, rules, cutoff)
        cases, impacts = evaluate(snapshot, rules, cutoff)
        payload = json.dumps(snapshot, sort_keys=True)
        digest = hashlib.sha256(json.dumps([cutoff, rules.version, payload, cases, impacts],
                                            sort_keys=True).encode()).hexdigest()
        previous = db.execute("SELECT * FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        now = utc(datetime.now(UTC))
        refresh(db,rules,cutoff,snapshot,now)
        if previous and previous["fingerprint"] == digest:
            return dict(previous)
        total = sum(i["amount_cents"] for i in impacts.values() if i["amount_cents"] is not None)
        db.execute("INSERT INTO revisions(fingerprint,cutoff,rule_version,batches_json,computed_at,"
                   "exception_count,total_cents,delta_cents,trigger_name) VALUES (?,?,?,?,?,?,?,?,?)",
                   (digest, cutoff, rules.version, json.dumps(snapshot["batches"]), now, len(cases),
                    total, total - previous["total_cents"] if previous else None, trigger))
        revision = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        _persist(db, cases, impacts, now, revision)
        db.execute("INSERT INTO current_snapshot VALUES (1,?) ON CONFLICT DO UPDATE SET payload=excluded.payload",
                   (payload,))
        return dict(db.execute("SELECT * FROM revisions ORDER BY revision DESC LIMIT 1").fetchone())


def import_and_reconcile(source: str, file_bytes: bytes, filename: str, received_at: datetime,
                         db: sqlite3.Connection, rules: Rules, as_of: datetime | None = None
                         ) -> tuple[BatchResult, dict]:
    """Single-file workspace entry point. Recompute only after the import commits."""
    result = ingest(source, file_bytes, filename, received_at, db, rules)
    return result, reconcile(db, rules, as_of, trigger=f"Import · {source} · {result.batch_id[:12]}")
