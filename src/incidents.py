"""Cutoff-aware indicators derived solely from synthetic file evidence."""

from datetime import datetime, timedelta
import re
import json
import sqlite3

from src.config import Rules

SOURCES = ("orders","tracking","invoices")


def coverage(db: sqlite3.Connection, rules: Rules, cutoff: str) -> list[dict]:
    latest = dict(db.execute("""SELECT source,max(received_at) FROM ingestion_batches
        WHERE received_at<=? AND accepted+duplicate>0 GROUP BY source""",(cutoff,)))
    latest.update(dict(db.execute("""SELECT f.carrier_code,max(f.received_at) FROM feed_receipts f
        JOIN ingestion_batches b USING(batch_id) WHERE b.source='tracking' AND f.received_at<=?
        AND b.accepted+b.duplicate>0 GROUP BY f.carrier_code""",(cutoff,))))
    rows = []
    for key in (*SOURCES,*rules.carriers):
        receipt = latest.get(key)
        age = datetime.fromisoformat(cutoff)-datetime.fromisoformat(receipt) if receipt else None
        state = "Unknown" if age is None else "Stale" if age>timedelta(hours=rules.receipt_hours) else "Received"
        rows.append(dict(scope=key,last=receipt,age=str(age) if receipt else None,state=state,
                         threshold_hours=rules.receipt_hours))
    return rows


def quality(a, carrier=None) -> list[dict]:
    """Public metadata only. Exclude raw uploads, parser fragments and untrusted values."""
    visible = {q["id"] for q in a.snapshot["quarantine"]
               if not carrier or (q["carrier_code"] or "Unknown")==carrier}
    rows = []
    reasons = {"INVALID_DATE":"Use a valid UTC timestamp","AMBIGUOUS_DATE":"Use an explicit ISO date",
        "MISSING_FIELD":"Required field missing","UNKNOWN_CARRIER":"Carrier code not recognized",
        "UNSUPPORTED_CURRENCY":"Unsupported currency code","INVALID_AMOUNT":"Invalid monetary value or currency prefix",
        "SCHEMA_MISMATCH":"Verify required columns, aliases and file format",
        "FILE_PARSE":"Unreadable source. Supply valid UTF-8 and check syntax",
        "ID_CONFLICT":"Same identifier with conflicting content","LIMIT_EXCEEDED":"Configured import limit exceeded",
        "UNKNOWN_STATUS":"Unsupported status or tier","INVALID_ID":"Invalid identifier format"}
    for r in a.db.execute("""SELECT q.quarantine_id AS id,q.code,q.field,b.source,b.batch_id AS batch,
            b.received_at AS received,r.source_record_id AS record,r.row_index AS row
            FROM quarantine q LEFT JOIN raw_records r USING(raw_id)
            JOIN ingestion_batches b ON b.batch_id=coalesce(q.failed_batch_id,r.batch_id)
            WHERE q.status='OPEN' ORDER BY b.received_at,b.source,r.row_index"""):
        if r["id"] in visible:
            item = dict(r,reason=reasons.get(r["code"],"Check the field against the source contract"))
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}",item["record"] or ""):
                item["record"] = None
            rows.append(item)
    return rows


def open_items(db) -> list[dict]:
    return [json.loads(r[0]) for r in db.execute(
        "SELECT details_json FROM incidents WHERE state='OPEN' ORDER BY incident_id")]


def refresh(db, rules, cutoff, snapshot, now):
    """Called only inside the reconciliation transaction. Never add financial exposure."""
    found = {}

    def flag(kind, scope, detail, step, owner="Integration support", severity="Warning"):
        key = f"{kind}:{scope}"
        found[key] = dict(id=key,type=kind,scope=scope,cutoff=cutoff,detail=detail,
                          owner=owner,severity=severity,next_step=step)

    for feed in coverage(db,rules,cutoff):
        key = feed["scope"]
        if feed["state"] == "Stale":
            flag("FEED_STALE",key,f"Last successful receipt {feed['last']} · age {feed['age']} · "
                 f"expected every {rules.receipt_hours} h. Live connectivity is unverified.",
                 "Check the export schedule, contact the source owner, validate backfill and recheck freshness.",
                 severity="High")
    batches = [dict(r) for r in db.execute("""SELECT * FROM ingestion_batches WHERE received_at<=?
        ORDER BY received_at DESC, processed_at DESC, rowid DESC""",(cutoff,))]
    for source in SOURCES:
        relevant = [b for b in batches if b["source"]==source and
                    (b["status"]=="FAILED" or b["accepted"]+b["duplicate"]>0)]
        if relevant and relevant[0]["status"]=="FAILED":
            b = relevant[0]
            flag("FILE_FAILED",source,f"File validation failed for batch {b['batch_id']} received {b['received_at']}.",
                 "Inspect file evidence and request a valid re-export.",severity="High")
    rows = list(db.execute("""SELECT b.source,b.received_at FROM quarantine q JOIN raw_records r USING(raw_id)
        JOIN ingestion_batches b USING(batch_id) WHERE q.status='OPEN' AND b.received_at<=?
        ORDER BY b.received_at""",(cutoff,)))
    latest = next((b for b in batches if b["total"]),None)
    high_rate = latest and latest["total"]>=rules.backlog_min_rows and (
        latest["quarantined"] >= rules.backlog_rate * latest["total"])
    if len(rows)>=rules.backlog_count or high_rate:
        sources = ", ".join(sorted({r[0] for r in rows}))
        detail = (f"{len(rows)} open rows · count threshold {rules.backlog_count}. "
                  f"Sources {sources or 'none'} · oldest receipt {rows[0][1] if rows else 'unavailable'}.")
        if latest:
            detail += (f" Latest parsed batch {latest['batch_id']} ({latest['source']}) rejected "
                       f"{latest['quarantined']}/{latest['total']} rows. Rate threshold "
                       f"{rules.backlog_rate*100}% with at least {rules.backlog_min_rows} rows.")
        flag("QUARANTINE_BACKLOG","workspace",detail,
             "Group by source, verify rejected fields with owners, replay approved fixes and reconcile again.",
             "Data integration team","High")
    for oid,g in snapshot["shipments"].items():
        if g["state"]["missing_tracking"]:
            flag("MISSING_TRACKING",oid,f"No matching credible tracking event for {oid}. A stall is unconfirmed.",
                 "Check shipment mapping and request the latest scan.","Carrier operations")
    existing = {r["incident_id"]:dict(r) for r in db.execute("SELECT * FROM incidents WHERE state='OPEN'")}
    for key in existing.keys()-found.keys():
        db.execute("UPDATE incidents SET state='CLEARED', last_seen=? WHERE incident_id=?",(now,key))
    for key,item in found.items():
        details = json.dumps(item,sort_keys=True)
        if existing.get(key,{}).get("details_json") != details:
            db.execute("""INSERT INTO incidents VALUES (?,?,?,?,'OPEN',?,?)
                ON CONFLICT(incident_id) DO UPDATE SET state='OPEN',details_json=excluded.details_json,
                last_seen=excluded.last_seen""",(key,item["type"],item["scope"],details,now,now))
