"""Plan a read-only batch or commit exactly one atomic import."""

import hashlib
import re
from decimal import Decimal
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from src.config import Rules
from .adapters import decode
from .validation import ALIASES, SOURCES, Invalid, normalize, utc


@dataclass
class Outcome:
    index: int
    record_id: str | None
    payload: str
    disposition: str
    values: dict | None = None
    error: Invalid | None = None
    related_raw_id: str | None = None


@dataclass
class BatchResult:
    batch_id: str
    input_count: int | None = None
    accepted: int = 0
    duplicates: int = 0
    quarantined: int = 0
    repeated: bool = False
    outcomes: list[Outcome] = field(default_factory=list)
    error: Invalid | None = None


def canonical(values: dict) -> dict:
    # Original formatting and arrival metadata do not change business identity.
    result = {k: v for k, v in values.items() if k not in
              {"raw_id", "received_at", "fx", "value_fx", "rate_fx", "rule_version",
               "amount_cents", "order_value_cents", "contracted_rate_cents"}}
    for key in ("original_amount", "original_rate", "original_value"):
        if key in result:
            result[key] = Decimal(re.sub(r"^[^0-9]+", "", result[key]))
    return result


def preview(source: str, file_bytes: bytes, filename: str, received_at: datetime,
            db: sqlite3.Connection, rules: Rules) -> BatchResult:
    """No writes. An exact repeat returns the original counters, never new rows."""
    if source not in SOURCES:
        raise ValueError("Unsupported source")
    batch = hashlib.sha256(source.encode() + b"\0" + file_bytes).hexdigest()
    old = db.execute("SELECT * FROM ingestion_batches WHERE batch_id=?", (batch,)).fetchone()
    if old:
        prior = BatchResult(batch, old["total"], old["accepted"] or 0, old["duplicate"] or 0,
                            old["quarantined"] or 0, True)
        if old["status"] == "FAILED":
            q = db.execute("SELECT * FROM quarantine WHERE failed_batch_id=?", (batch,)).fetchone()
            prior.error = Invalid(q["code"], q["field"], q["reason"].removeprefix(q["field"] + ": "))
        return prior
    result = BatchResult(batch)
    try:
        rows = decode(source, file_bytes, filename, rules)
    except Invalid as exc:
        result.error = exc
        return result
    result.input_count = len(rows)
    table, key, _ = SOURCES[source]
    seen = {}
    for index, row in enumerate(rows, 1):
        payload = json.dumps(row, default=str, ensure_ascii=False)
        item = Outcome(index, None, payload, "QUARANTINE")
        result.outcomes.append(item)
        try:
            if not isinstance(row, dict):
                raise Invalid("SCHEMA_MISMATCH", "row", "expected object or matching CSV column count")
            item.record_id = next((str(v).strip() for k, v in row.items()
                                   if ALIASES.get(k, k) == key and v is not None), None)
            values = normalize(source, row, utc(received_at), rules)
            item.values = values
            record_id = values[key]
            previous = seen.get(record_id)
            if previous is None:
                previous = db.execute(f"SELECT * FROM {table} WHERE {key}=?", (record_id,)).fetchone()
            if previous:
                item.related_raw_id = previous["raw_id"]
                if canonical(dict(previous)) != canonical(values):
                    raise Invalid("ID_CONFLICT", key, f"changed content for {record_id} against {item.related_raw_id}")
                item.disposition = "DUPLICATE"
                result.duplicates += 1
            else:
                seen[record_id] = dict(values, raw_id=f"{batch}:{index}")
                item.disposition = "ACCEPTED"
                result.accepted += 1
        except Invalid as exc:
            item.error = exc
            result.quarantined += 1
    return result


def _save(db, result, source, received, filename, content, now, rules):
    batch = result.batch_id
    failed = result.error is not None
    counts = (None,) * 3 if failed else (result.accepted, result.duplicates, result.quarantined)
    db.execute("INSERT INTO ingestion_batches(batch_id,source,fingerprint,filename,received_at,"
               "processed_at,status,total,accepted,duplicate,quarantined) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (batch, source, batch, filename, received, now, "FAILED" if failed else "PROCESSED",
                result.input_count, *counts))
    if failed:
        err = result.error
        db.execute("INSERT INTO quarantine(quarantine_id,failed_batch_id,file_evidence,code,field,reason)"
                   " VALUES (?,?,?,?,?,?)", (batch, batch, content[:rules.max_file_bytes], err.code, err.field, str(err)))
        return
    db.execute("INSERT INTO source_files VALUES (?,?,?)", (batch, content, rules.version))
    carriers = set()
    for item in result.outcomes:
        raw = f"{batch}:{item.index}"
        err = item.error
        db.execute("INSERT INTO raw_records VALUES (?,?,?,?,?,?,?,?,?)",
                   (raw, batch, item.index, source, item.payload, hashlib.sha256(item.payload.encode()).hexdigest(),
                    item.record_id, item.disposition, err.code if err else None))
        if err:
            db.execute("INSERT INTO quarantine(quarantine_id,raw_id,code,field,reason) VALUES (?,?,?,?,?)",
                       (raw, raw, err.code, err.field, str(err)))
            continue
        carriers.add(item.values["carrier_code"])
        if item.disposition == "ACCEPTED":
            # Identifiers come only from the fixed normalizer, never upload headers.
            data = dict(item.values, raw_id=raw)
            db.execute(f"INSERT INTO {SOURCES[source][0]} ({','.join(data)}) "
                       f"VALUES ({','.join('?' for _ in data)})", tuple(data.values()))
    db.executemany("INSERT INTO feed_receipts VALUES (?,?,?)",
                   [(batch, carrier, received) for carrier in sorted(carriers)])


def ingest(source: str, file_bytes: bytes, filename: str, received_at: datetime,
           db: sqlite3.Connection, rules: Rules) -> BatchResult:
    """Serialize classification with writes. Database failures leave only a rejected attempt."""
    if db.in_transaction:
        raise ValueError("Import requires an idle connection")
    now, attempt = utc(datetime.now(UTC)), uuid4().hex
    sql = "INSERT INTO ingestion_attempts VALUES (?,?,?,?,?)"
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            result = preview(source, file_bytes, filename, received_at, db, rules)
            if not result.repeated:
                _save(db, result, source, utc(received_at), filename, file_bytes, now, rules)
            state = "repeated" if result.repeated else "rejected" if result.error else "processed"
            db.execute(sql, (attempt, result.batch_id, now, state, filename))
        return result
    except sqlite3.DatabaseError:
        with db:
            db.execute(sql, (attempt, None, now, "rejected", f"{source} {filename}: database failure"))
        raise
