"""Independent contracts for T-A1 through T-A5."""

import json
import sqlite3
from datetime import timedelta

import pytest

from scripts.generate_seed import generate
from src.config import ROOT, load_rules
from src.ingestion.pipeline import ingest, preview
from src.seed import seed

DATA = ROOT / "data"
EXPECTED = json.loads((DATA / "expected_cases.json").read_text())
RULES = load_rules()
EVENT = json.loads((DATA / "clean/tracking.json").read_bytes())[0]


def send(db, rows, source="tracking", method=ingest, rules=RULES, when=RULES.as_of):
    return method(source, json.dumps(rows).encode(), "increment.json", when, db, rules)


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_reproduce(tmp_path):
    for folder in ("one", "two"):
        generate(tmp_path / folder)
        for group in ("clean", "raw"):
            for path in (DATA / group).iterdir():
                assert (tmp_path / folder / group / path.name).read_bytes() == path.read_bytes()


def test_default_and_repeats(db):
    batches = seed(db, RULES)
    accepted, duplicates, errors = {}, [], {}
    for source, result in zip(("orders", "tracking", "invoices"), batches, strict=True):
        assert not result.repeated and not result.error
        assert result.input_count == result.accepted + result.duplicates + result.quarantined
        assert [result.input_count, result.accepted, result.duplicates, result.quarantined] == EXPECTED["counts"][source]
        for row in result.outcomes:
            if row.disposition == "ACCEPTED":
                accepted[row.record_id] = row.values
            elif row.disposition == "DUPLICATE":
                duplicates.append(row.record_id)
            else:
                errors[row.record_id] = [row.error.code, row.error.field]
    assert duplicates == EXPECTED["duplicates"]
    assert errors == EXPECTED["quarantine"]
    for key, values in EXPECTED["accepted"].items():
        assert accepted[key].items() >= values.items()
    for _ in range(2):
        assert all(r.repeated for r in seed(db, RULES))
    assert [count(db, table) for table in ("ingestion_batches", "ingestion_attempts", "orders",
            "tracking_events", "invoices", "raw_records", "quarantine", "feed_receipts",
            "source_files")] == [3, 9, 80, 313, 100, 504, 8, 12, 3]
    assert db.execute("SELECT status FROM tracking_events WHERE event_id='E-001-1'").fetchone()[0] == "PickedUp"
    assert db.execute("SELECT count(*) FROM quarantine JOIN raw_records USING(raw_id) "
                      "JOIN ingestion_batches USING(batch_id) WHERE reason<>'' AND processed_at IS NOT NULL "
                      "AND quarantine.status='OPEN'").fetchone()[0] == 8
    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_clean_and_arrival(db):
    results = seed(db, RULES, DATA / "clean")
    assert [r.accepted for r in results] == [1, 4, 1]
    assert all(r.input_count == r.accepted for r in results)
    events = db.execute("SELECT * FROM tracking_events ORDER BY occurred_at").fetchall()
    assert events[1]["received_at"] > events[-1]["received_at"]
    assert events[-1]["status"] == "Delivered"
    assert count(db, "quarantine") == 0


def test_read_only_then_incremental(db):
    row = dict(EVENT, event_id="new", order_id="unknown")
    rows = [row, row, dict(row, status="Delayed")]
    changes = db.total_changes
    p = send(db, rows, method=preview)
    assert db.total_changes == changes and not db.in_transaction
    assert (p.accepted, p.duplicates, p.quarantined) == (1, 1, 1)
    result = send(db, rows)
    assert result.batch_id == p.batch_id
    other = dict(row, event_id="other")
    result = send(db, [row, other], when=RULES.as_of + timedelta(hours=1))
    assert (result.accepted, result.duplicates) == (1, 1)
    assert count(db, "orders") == 0 and count(db, "tracking_events") == 2
    assert count(db, "feed_receipts") == 2
    assert count(db, "raw_records") == 5
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE raw_records SET original_payload='changed'")


@pytest.mark.parametrize("source,name,content,code", [
    ("tracking", "bad.json", b"[{", "FILE_PARSE"),
    ("orders", "bad.csv", bytes([255]), "FILE_PARSE"),
    ("orders", "bad.csv", (DATA / "clean/invoices.csv").read_bytes(), "SCHEMA_MISMATCH"),
    ("tracking", "bad.csv", b"abc", "SCHEMA_MISMATCH"),
    ("invoices", "bad.json", b'[{"amount":1,"amount":2}]', "FILE_PARSE"),
])
def test_file_failure(db, source, name, content, code):
    args = source, content, name, RULES.as_of, db, RULES
    assert preview(*args).error.code == code and not count(db, "quarantine")
    result = ingest(*args)
    assert result.input_count is None and result.error.code == code
    assert ingest(*args).repeated
    assert count(db, "raw_records") == 0 and count(db, "quarantine") == 1
    assert db.execute("SELECT file_evidence FROM quarantine").fetchone()[0] == content


def test_limits(db):
    for overrides in ({"max_rows": 1}, {"max_file_bytes": 10}):
        result = send(db, [EVENT, EVENT], rules=RULES.model_copy(update=overrides), method=preview)
        assert result.error.code == "LIMIT_EXCEEDED"


def test_missing_header_alias_conflict(db):
    raw = (DATA / "clean/orders.csv").read_bytes()
    for original, replacement, code in [(b"carrier_code", b"unknown", "MISSING_FIELD"),
                                         (b"customer_name", b"promised_at", "SCHEMA_MISMATCH")]:
        result = ingest("orders", raw.replace(original, replacement), "erp.csv", RULES.as_of, db, RULES)
        assert result.outcomes[0].error.code == code
    assert ingest("orders", raw, "erp.csv", RULES.as_of, db, RULES).accepted == 1


def test_currency_and_json_wrappers(db):
    bill = dict(invoiceId="x", orderId="orphan", shipment_id="s", carrierCode="c01",
                amount="1.005", currency_code="usd", issued_at="2026-12-10T01:00:00+05:30",
                charge_type="freight", billing_status="paid")
    result = send(db, {"records": [bill, dict(bill, invoiceId="y", amount="0.50", currency_code="INR")]}, "invoices")
    assert [r.values["amount_cents"] for r in result.outcomes] == [101, 1]
    assert result.outcomes[0].values["issued_at"] == "2026-12-09T19:30:00.000000Z"


def test_atomic_failure(db):
    db.execute("CREATE TRIGGER fail BEFORE INSERT ON tracking_events WHEN NEW.event_id='bad' "
               "BEGIN SELECT RAISE(ABORT,'simulated failure'); END")
    with pytest.raises(sqlite3.IntegrityError):
        send(db, [EVENT, dict(EVENT, event_id="bad")])
    for table in ("ingestion_batches", "tracking_events", "raw_records", "source_files", "feed_receipts"):
        assert count(db, table) == 0
    assert db.execute("SELECT disposition FROM ingestion_attempts").fetchone()[0] == "rejected"


def test_precision_conflict_and_generated_receipt(db):
    bill = dict(invoice_id="i", order_id="o", shipment_id="s", carrier_code="C02",
                charge_type="Freight", billing_status="Issued", issued_at="2026-12-03",
                amount="1.001", currency="USD")
    result = send(db, [bill, dict(bill, amount="USD 1.0010"), dict(bill, amount="1.002")], "invoices")
    assert (result.accepted, result.duplicates, result.quarantined) == (1, 1, 1)
    assert result.outcomes[-1].error.code == "ID_CONFLICT"
    event = dict(EVENT)
    del event["received_at"]
    assert send(db, [event]).accepted == 1
    assert send(db, [dict(event, extra="retry")], when=RULES.as_of + timedelta(hours=1)).duplicates == 1


def test_order_json_and_provenance(db):
    row = dict(orderId=" A ", customer_id="B", customer_name="Example", customer_tier="standard",
               carrier_code="c03", shipment_id="C", order_value="10", currency_code="GBP",
               contracted_rate="1", created_at="2026-12-01", promised_delivery="31/12/2026",
               order_status="active", extra="preserved")
    content = json.dumps({"orders": [row]}).encode()
    item = ingest("orders", content, "orders.json", RULES.as_of, db, RULES).outcomes[0]
    assert item.values["order_id"] == "A" and item.values["order_value_cents"] == 1250
    assert item.values["promised_at"] == "2026-12-31T23:59:59.000000Z"
    assert db.execute("SELECT content FROM source_files").fetchone()[0] == content
    assert json.loads(item.payload) == row


def test_malformed_rows_and_ambiguous_time(db):
    result = send(db, [None, dict(EVENT, occurred_at="03-04-2026"), EVENT])
    assert [x.error.code if x.error else None for x in result.outcomes] == [
        "SCHEMA_MISMATCH", "AMBIGUOUS_DATE", None]
