"""Non-destructive correction of a single rejected field via the shared file pipeline."""

import json
import sqlite3
from datetime import UTC, datetime

from src.analytics import Analytics
from src.config import Rules
from src.db import write
from src.ingestion.pipeline import ingest, preview
from src.ingestion.validation import ALIASES, utc
from src.operations import comparison
from src.reconciliation.engine import reconcile
from src.workflows import ACTOR, audit

EDITABLE = {
    "created_at": "YYYY-MM-DD or ISO 8601 timestamp",
    "promised_at": "YYYY-MM-DD or ISO 8601 timestamp",
    "cancelled_at": "ISO 8601 cancellation timestamp",
    "occurred_at": "ISO 8601 occurrence, for example 2026-12-05T08:00:00Z",
    "received_at": "ISO 8601 source receipt",
    "carrier_code": "Verified carrier code C01, C02, C03 or C04",
    "customer_tier": "Enterprise or Standard from the ERP",
    "order_id": "Exact ERP identifier from the source owner",
    "status": "PickedUp, InTransit, Delayed, OutForDelivery or Delivered",
}


def correction(db, qid: str) -> dict:
    row = db.execute("""SELECT q.*,r.source,r.original_payload,r.source_record_id,b.received_at
        FROM quarantine q LEFT JOIN raw_records r USING(raw_id)
        JOIN ingestion_batches b ON b.batch_id=coalesce(r.batch_id,q.failed_batch_id)
        WHERE q.quarantine_id=?""", (qid,)).fetchone()
    if not row:
        raise ValueError("Unknown quarantine entry.")
    data = dict(row)
    payload = json.loads(row["original_payload"]) if row["original_payload"] else None
    field = row["field"]
    reason = ""
    if row["code"] == "ID_CONFLICT":
        reason = "Accepted ID protected. Request a verified source correction and review the collision."
    elif field not in EDITABLE or not isinstance(payload, dict) or row["code"] == "SCHEMA_MISMATCH":
        reason = "Request a corrected source file and import it through Data Hub. Direct edits are restricted."
    names = [k for k in payload if ALIASES.get(k,k) == field] if isinstance(payload, dict) else []
    if len(names) > 1:
        reason = "Resolve conflicting aliases in the source file."
    return dict(data, original=payload, blocked=reason, key=names[0] if names else field)


def _plan(db, rules, entry, changes, cutoff):
    if entry["blocked"]:
        raise ValueError(entry["blocked"])
    if entry["status"] != "OPEN" or entry["received_at"] > utc(cutoff):
        raise ValueError("This row is not open at the reporting cutoff.")
    if set(changes) != {entry["field"]} or not isinstance(changes[entry["field"]], str):
        raise ValueError("Only the rejected, allowlisted field may change.")
    edited = dict(entry["original"])
    edited[entry["key"]] = changes[entry["field"]]
    content = json.dumps({"correction_of": entry["quarantine_id"], "records": [edited]},
                         sort_keys=True, ensure_ascii=False).encode()
    args = (entry["source"], content, "correction.json", cutoff, db, rules)
    result = preview(*args)
    if result.error or result.repeated:
        raise ValueError(str(result.error or "Correction already imported. Review its evidence."))
    item = result.outcomes[0]
    if item.error:
        raise ValueError(f"{item.error.code} · {item.error}")
    return args, edited, item


def check(db, rules: Rules, qid: str, changes: dict):
    cutoff = datetime.fromisoformat(Analytics(db).revision["cutoff"])
    return _plan(db, rules, correction(db,qid), changes, cutoff)[1:]


def replay(db: sqlite3.Connection, rules: Rules, qid: str, changes: dict, reason: str,
           actor=ACTOR) -> dict:
    """After a database rollback, record the failure separately if storage is writable."""
    try:
        return _commit(db, rules, qid, changes, reason, actor)
    except sqlite3.DatabaseError as failure:
        try:
            with write(db):
                row = correction(db, qid)
                revision = db.execute("SELECT max(revision) FROM revisions").fetchone()[0]
                audit(db, "quarantine", qid, "REPLAY_FAILED", row["status"], row["status"],
                      "Database transaction rolled back", dict(revision=revision, changes=changes,
                      reason=reason, evidence=row["raw_id"], failure=type(failure).__name__), actor)
        except sqlite3.DatabaseError as log_error:
            failure.add_note(f"Audit unavailable: {type(log_error).__name__}")
        raise


def _commit(db, rules, qid, changes, reason, actor):
    """Audit a rejected proposal or commit the raw link, normalized row and projection together."""
    with write(db):
        before = Analytics(db)
        entry = correction(db, qid)
        if entry["status"] == "REPLAYED":
            return {"status":"ALREADY_REPLAYED", "replacement":entry["replacement_raw_id"]}
        cutoff = datetime.fromisoformat(before.revision["cutoff"])
        try:
            if not 8 <= len(reason.strip()) <= 1000:
                raise ValueError("Provide the correction basis in 8–1,000 characters.")
            args, edited, item = _plan(db, rules, entry, changes, cutoff)
        except ValueError as exc:
            audit(db, "quarantine", qid, "REPLAY_FAILED", "OPEN", "OPEN", str(exc),
                  dict(revision=before.revision["revision"], changes=changes, reason=reason,
                       evidence=entry["raw_id"]), actor)
            return {"status":"FAILED", "error":str(exc)}
        batch = ingest(*args, join=True)
        replacement = f"{batch.batch_id}:1"
        db.execute("""UPDATE quarantine SET status='REPLAYED',correction_payload=?,replayed_at=?,
                    replacement_raw_id=? WHERE quarantine_id=? AND status='OPEN'""",
                   (json.dumps(edited), utc(datetime.now(UTC)), replacement, qid))
        reconcile(db, rules, cutoff, join=True, trigger=f"Replay · {item.record_id}")
        result = comparison(before, Analytics(db), batch)
        result.update(status="REPLAYED", replacement=replacement, evidence=entry["raw_id"],
                      changes=changes, disposition=item.disposition)
        audit(db, "quarantine", qid, "REPLAY", "OPEN", "REPLAYED", reason, result, actor)
        return result
