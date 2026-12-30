"""Audited operator actions. No financial component is mutated by this service."""

import json
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from src.analytics import Analytics, Scope
from src.db import write
from src.ingestion.validation import utc

ACTOR = "demo-operator"
TRANSITIONS = {
    "OPEN": {"APPROVE": "DISPUTE_APPROVED", "ESCALATE": "ESCALATED", "RESOLVE": "RESOLVED"},
    "DISPUTE_APPROVED": {"ESCALATE": "ESCALATED", "RESOLVE": "RESOLVED"},
    "ESCALATED": {"APPROVE": "DISPUTE_APPROVED", "RESOLVE": "RESOLVED"},
    "RESOLVED": {"REOPEN": "OPEN"},
}


def audit(db, kind, target, action, old, new, note, metadata, actor=ACTOR):
    db.execute("INSERT INTO audit_log VALUES (?,?,?,?,?,?,?,?,?,?)",
               (uuid4().hex, kind, target, action, actor, old, new, note,
                utc(datetime.now(UTC)), json.dumps(metadata, ensure_ascii=False)))


def eligible(case: dict) -> bool:
    return (case["exposure_key"].startswith("FREIGHT:") and not case["shared"]
            and (case["allocated_cents"] or 0) > 0)


def options(case: dict, dispute) -> dict:
    state = case["workflow_state"]
    choices = TRANSITIONS[state].copy()
    if not eligible(case):
        choices.pop("APPROVE", None)
    if dispute and dispute["submitted_at"]:
        choices.pop("APPROVE", None)
    elif dispute and state in ("DISPUTE_APPROVED", "ESCALATED") and (
            dispute["approved_cents"] == case["allocated_cents"] and dispute["exposure_key"] == case["exposure_key"]):
        choices["SUBMIT"] = state
    return choices


def act(db: sqlite3.Connection, cid: str, action: str, note: str, *,
        actor=ACTOR, expected_state=None, revision=None) -> bool:
    """Reject stale forms and invalid transitions. Return False for repeated clicks."""
    with write(db):
        service = Analytics(db)
        case = service.cases.get(cid)
        if not case:
            raise ValueError("Select a currently detected exception.")
        previous = case["workflow_state"]
        dispute = db.execute("SELECT * FROM disputes WHERE exception_id=?", (cid,)).fetchone()
        if action == "SUBMIT" and dispute and dispute["submitted_at"]:
            return False
        if any(edges.get(action) == previous for edges in TRANSITIONS.values()):
            last = db.execute("SELECT action FROM audit_log WHERE target_type='exception' AND target_id=? "
                              "ORDER BY rowid DESC LIMIT 1", (cid,)).fetchone()
            if last and last[0] == action:
                return False
        if (expected_state and previous != expected_state) or (revision and revision != service.revision["revision"]):
            raise ValueError("The case changed. Review the current evidence first.")
        target = options(case, dispute).get(action)
        if not target:
            raise ValueError(f"{action} is unavailable for this case in {previous}.")
        note = note.strip()
        if not 8 <= len(note) <= 1000 or len(set(note.lower())) < 4 or not any(c.isalpha() for c in note):
            raise ValueError("Provide a specific reason or evidence reference (8–1,000 characters).")
        now = utc(datetime.now(UTC))
        if action == "APPROVE":
            db.execute("""INSERT INTO disputes VALUES (?,?,?,?,NULL,NULL)
                ON CONFLICT(exception_id) DO UPDATE SET approved_cents=excluded.approved_cents,
                exposure_key=excluded.exposure_key, approved_at=excluded.approved_at""",
                (cid, case["exposure_key"], case["allocated_cents"], now))
        elif action == "SUBMIT":
            db.execute("UPDATE disputes SET submission_reference=?, submitted_at=? WHERE exception_id=?",
                       (note, now, cid))
        db.execute("UPDATE exceptions SET workflow_state=? WHERE exception_id=?", (target, cid))
        audit(db, "exception", cid, action, previous, target, note,
              dict(revision=service.revision["revision"], evidence=case["evidence"],
                   exposure_key=case["exposure_key"], allocated_cents=case["allocated_cents"]), actor)
        return True


def recovery(service: Analytics, scope: Scope = Scope()) -> dict:
    """Approved and submitted are overlapping snapshots, never incremental loss or cash."""
    ledger = {r["exception_id"]: dict(r) for r in service.db.execute("SELECT * FROM disputes")}
    rows, approved, submitted = [], {}, {}
    cases = service.exceptions(scope)
    for case in cases:
        if not eligible(case):
            continue
        cid, key = case["exception_id"], case["exposure_key"]
        entry = ledger.get(cid)
        if entry:
            approved[key] = entry["approved_cents"]
            if entry["submitted_at"]:
                submitted[key] = entry["approved_cents"]
        rows.append(dict(exception=cid, invoice=case["facts"]["record"], state=case["workflow_state"],
                         detected=case["allocated_cents"], approved=approved.get(key), submitted=submitted.get(key),
                         reference=entry["submission_reference"] if entry else None))
    return dict(summary=service.summary(scope), approved=sum(approved.values()), submitted=sum(submitted.values()),
                escalated=[c["exception_id"] for c in cases if c["workflow_state"] == "ESCALATED"],
                resolved=[c["exception_id"] for c in cases if c["workflow_state"] == "RESOLVED"], rows=rows)


def history(db, action="", target="") -> list:
    return [dict(r) for r in db.execute("""SELECT a.*,r.source_record_id FROM audit_log a
        LEFT JOIN raw_records r ON a.target_type='quarantine' AND r.raw_id=a.target_id
        WHERE (?='' OR action=?) AND (instr(lower(target_id),lower(?))>0 OR
        instr(lower(r.source_record_id),lower(?))>0)
        ORDER BY event_time_utc DESC,a.rowid DESC""", (action, action, target, target))]
