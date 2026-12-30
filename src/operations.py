"""Transactional change summaries for replay and simulation."""

from src.analytics import Analytics


def metrics(a: Analytics) -> dict:
    summary = a.summary()
    return dict(revision=a.revision["revision"], exceptions=summary["exception_count"],
                cents=summary["total_risk_cents"], unknown=summary["unknown_count"],
                quarantine=summary["quarantine_open_count"])


def comparison(before: Analytics, after: Analytics, batch) -> dict:
    old, new = metrics(before), metrics(after)
    records = [r.record_id for r in batch.outcomes]
    affected = sorted(cid for cid,c in after.cases.items() if cid not in before.cases
                      or c["facts"]["record"] in records or c["order_id"] in records
                      or before.cases[cid]["allocated_cents"] != c["allocated_cents"])
    return dict(before=old, after=new, delta=new["cents"]-old["cents"], affected=affected,
                cleared=sorted(before.cases.keys()-after.cases.keys()), records=records,
                batch=batch.batch_id, repeated=batch.repeated, accepted=batch.accepted,
                duplicates=batch.duplicates, quarantined=batch.quarantined, revision=new["revision"])
