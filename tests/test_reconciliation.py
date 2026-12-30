"""Independent checks for T-B1 through T-B9 and T-C1."""

import csv
import json
from datetime import UTC, datetime, timedelta
from itertools import product

import pytest

from scripts.executive_snapshot import export, markdown
from src.analytics import Analytics, Scope
from src.config import ROOT, load_rules
from src.ingestion.pipeline import ingest
from src.reconciliation.engine import import_and_reconcile, reconcile
from src.seed import seed

RULES = load_rules()
DATA = ROOT / "data"
EXPECTED = json.loads((DATA / "expected_cases.json").read_text())
BASE = next(csv.DictReader((DATA / "clean/orders.csv").read_text().splitlines()))
EVENT = json.loads((DATA / "clean/tracking.json").read_bytes())[0]
BILL = next(csv.DictReader((DATA / "clean/invoices.csv").read_text().splitlines()))
EARLY = datetime(2026, 12, 1, tzinfo=UTC)


def send(db, source, *rows, receipt=EARLY):
    return ingest(source, json.dumps(rows).encode(), "test.json", receipt, db, RULES)


@pytest.fixture
def demo(db):
    seed(db, RULES)
    reconcile(db, RULES)
    return Analytics(db)


@pytest.mark.parametrize("record,category,label,key,amount", EXPECTED["future"])
def test_independent_cases(demo, record, category, label, key, amount):
    matches = [c for c in demo.exceptions() if c["facts"]["record"] == record]
    if category is None:
        assert not matches
        assert any(r["source_record_id"] == record for r in demo.db.execute(
            "SELECT source_record_id FROM raw_records WHERE disposition='ACCEPTED'"))
        return
    case, = [c for c in matches if c["type"] == category]
    assert case["allocated_cents"] == amount
    assert case["exposure_key"] == (key or "UNKNOWN:" + case["exception_id"])
    assert case["exception_id"] in case["calculation"]["associated"]
    assert case["facts"]["reason"] and case["calculation"]["rule_version"] == "demo-v1"
    if label == "shared":
        assert case["shared"] and case["amount_cents"] == 10000
    if label == "ID collision":
        raw = demo.evidence(case["exception_id"])["raw"]
        assert {r["disposition"] for r in raw if r["source_record_id"] == record} == {"ACCEPTED", "QUARANTINE"}


def test_sql_source_and_rollups(db, demo):
    # Independent fixed fixture reconstruction from normalized inputs, without exception tables.
    values = db.execute("""
        SELECT sum(CASE customer_tier WHEN 'Enterprise' THEN (order_value_cents*5+50)/100
                        ELSE (order_value_cents*2+50)/100 END)
        FROM orders WHERE order_id IN ('ORD-002','ORD-003','ORD-004','ORD-007','ORD-008')""").fetchone()[0]
    bills = db.execute("""
        SELECT sum(CASE WHEN invoice_id IN ('INV-010','INV-DUP','INV-ORPHAN') THEN amount_cents
                        ELSE amount_cents-contracted_rate_cents END)
        FROM invoices LEFT JOIN orders USING(order_id)
        WHERE invoice_id IN ('INV-010','INV-DUP','INV-ORPHAN','INV-012','INV-014','INV-015')""").fetchone()[0]
    assert (values, bills) == (38000, 35101)
    row = db.execute("SELECT sum(amount_cents),count(*),count(amount_cents) FROM financial_impacts WHERE active").fetchone()
    assert tuple(row) == (73101, 14, 11)
    s = demo.summary()
    assert s["total_risk_cents"] == values + bills == demo.revision["total_cents"]
    assert (s["incurred_penalty_cents"], s["disputable_charge_cents"], s["potential_cents"]) == (24000,29101,20000)
    assert (s["unknown_count"], s["exception_count"], s["stalled_count"]) == (3,15,3)
    assert s["verified_recovery_cents"] is None
    assert s["sla"] == dict(numerator=3, denominator=74, percent="4.05")
    assert s["sla_by_tier"]["Enterprise"] == dict(numerator=2, denominator=37, percent="5.41")
    assert s["sla_by_tier"]["Standard"] == dict(numerator=1, denominator=37, percent="2.70")
    assert s["quarantine_open_count"] == 8 and s["orders_with_tracking"] == 79
    assert {k:v["total_risk_cents"] for k,v in s["by_carrier_code"].items()} == {
        "C01":6000, "C02":18101, "C03":9000, "C04":40000}
    for carrier, tier, category in product([None, *s["by_carrier_code"]], [None, *s["by_tier"]], [None, *s["by_type"]]):
        scoped = demo.summary(Scope(carrier, tier, category))
        total = db.execute("""SELECT coalesce(sum(amount_cents),0) FROM financial_impacts WHERE active
            AND (? IS NULL OR carrier_code=?) AND (? IS NULL OR coalesce(tier,'Unknown')=?)
            AND (? IS NULL OR category=?)""", (carrier,carrier,tier,tier,category,category)).fetchone()[0]
        assert scoped["total_risk_cents"] == total
        for group in ("by_carrier_code", "by_tier", "by_type"):
            assert sum(r["total_risk_cents"] for r in scoped[group].values()) == total
    stalled = demo.summary(Scope(category="STALLED_SHIPMENT"))
    assert stalled["total_risk_cents"] == 14000 and stalled["sla"] == s["sla"]
    assert demo.summary(Scope(tier="Unknown"))["sla"]["percent"] is None
    assert demo.summary(Scope(carrier="Unknown"))["quarantine_open_count"] == 1
    assert demo.summary(Scope(tier="Standard", category="SLA_BREACH"))["quarantine_open_count"] == 8


def test_rankings_and_export(demo):
    assert [(a["action"], a["total_risk_cents"]) for a in demo.top_actions()] == [
        ("billing",29101), ("sla",24000), ("recovery",14000)]
    assert [x["case"]["exception_id"] for x in demo.top_cases()] == [
        "BILL:INV-DUP:DUPLICATE_CHARGE","SLA:ORD-002","SLA:ORD-004"]
    text = markdown(export(demo))
    assert all(part in text for part in ("INV-012","INV-DUP","$731.01","E-004-3","$100.00","$150.00"))


def test_repeat_preserve_and_reopen(db, demo):
    with db:
        db.execute("UPDATE exceptions SET workflow_state='RESOLVED' WHERE exception_id='SLA:ORD-002'")
    for _ in range(2):
        assert all(r.repeated for r in seed(db,RULES))
        assert reconcile(db,RULES) == demo.revision
        assert Analytics(db).cases.keys() == demo.cases.keys()
    later = reconcile(db,RULES,RULES.as_of + timedelta(seconds=1))
    assert later["delta_cents"] == 10000
    assert Analytics(db).cases["SLA:ORD-002"]["workflow_state"] == "RESOLVED"
    before = reconcile(db,RULES,RULES.as_of - timedelta(seconds=1))
    assert before["exception_count"] == before["total_cents"] == 0
    assert not Analytics(db).cases
    assert db.execute("SELECT count(*) FROM exceptions WHERE detected_state='CLEARED'").fetchone()[0] == 16
    assert reconcile(db,RULES)["total_cents"] == 73101
    assert Analytics(db).cases["SLA:ORD-002"]["workflow_state"] == "OPEN"
    assert db.execute("SELECT count(*) FROM audit_log WHERE action='REOPEN'").fetchone()[0] == 15


def test_clean_and_out_of_order(db):
    seed(db, RULES, DATA / "clean")
    rev = reconcile(db,RULES)
    assert rev["total_cents"] == rev["exception_count"] == 0
    a = Analytics(db)
    assert a.summary()["sla"]["denominator"] == 1 and not a.top_cases()
    assert a.shipment("ORD-001")["state"]["status"] == "Delivered"


def test_cutoff_occurrence_receipt_and_missing(db):
    send(db,"orders",BASE)
    send(db,"tracking",dict(EVENT, status="Delivered", received_at="2026-12-24T00:00:00Z"),
         dict(EVENT,event_id="future", occurred_at="2026-12-25T01:00:00Z"))
    send(db,"invoices",dict(BILL, amount="500"))
    reconcile(db,RULES,datetime(2026,12,21,tzinfo=UTC))
    a = Analytics(db)
    assert list(a.cases) == ["SLA:ORD-001"]
    assert a.shipment("ORD-001")["state"]["missing_tracking"]
    assert a.evidence("SLA:ORD-001")["missing"] == ["tracking","invoices"]
    assert reconcile(db,RULES,datetime(2026,12,24,tzinfo=UTC))["exception_count"] == 0
    reconcile(db,RULES)
    assert Analytics(db).summary()["sla"]["denominator"] == 0


def test_orphan_resolution_and_mismatches(db):
    send(db,"tracking",EVENT)
    send(db,"invoices",BILL)
    assert reconcile(db,RULES)["total_cents"] == 10000
    assert Analytics(db).shipment("ORD-001")["order"] is None
    send(db,"orders",dict(BASE,promised_delivery_date="2027-01-01"))
    send(db,"tracking",dict(EVENT,event_id="m",carrier_code="C02"))
    send(db,"invoices",dict(BILL,invoice_id="x",shipment_id="other"),dict(BILL,invoice_id="y",carrier_code="C04"))
    reconcile(db,RULES)
    a = Analytics(db)
    assert not any(c["subtype"].startswith("ORPHAN") for c in a.exceptions())
    assert "CARRIER_MISMATCH:m" in a.cases
    assert a.summary()["potential_cents"] == 24000 and not a.summary()["disputable_charge_cents"]


def test_cancellation_precedence_and_claims(db):
    send(db,"orders",dict(BASE,order_status="Cancelled",cancelled_at="2026-12-15"))
    send(db,"invoices",BILL,dict(BILL,invoice_id="two",amount="150"),
         dict(BILL,invoice_id="credit",charge_type="Credit",billing_status="Credit"))
    send(db,"tracking",dict(EVENT,status="Delivered"))
    reconcile(db,RULES)
    a = Analytics(db)
    assert a.summary()["disputable_charge_cents"] == 25000
    assert sorted(c["subtype"] for c in a.exceptions()) == ["CANCELLED_BILL","CANCELLED_BILL","STATUS_CONFLICT"]


def test_equal_time_uncertain(db):
    send(db,"orders",BASE)
    send(db,"tracking",EVENT,dict(EVENT,event_id="same",status="Delivered"))
    reconcile(db,RULES)
    a = Analytics(db)
    assert list(a.cases) == ["STATUS:ORD-001"]
    assert not a.summary()["has_quantified"] and a.summary()["sla"]["denominator"] == 0


def test_terminal_collision_blocks_definitive_sla(db):
    send(db, "orders", BASE)
    send(db, "tracking", EVENT, dict(EVENT, status="Delivered"))
    reconcile(db, RULES)
    a = Analytics(db)
    assert a.shipment("ORD-001")["state"]["status"] == "Uncertain"
    assert a.summary()["sla"]["denominator"] == 0
    assert [c["subtype"] for c in a.exceptions()] == ["ID_CONFLICT"]


def test_incremental_refresh_and_invoice_collision(db):
    send(db, "orders", BASE)
    reconcile(db, RULES)
    send(db, "tracking", dict(EVENT, status="Delivered"))
    with pytest.raises(ValueError, match="New inputs"):
        Analytics(db)
    payload = json.dumps([dict(BILL, amount="150"), dict(BILL, amount="200")]).encode()
    result, rev = import_and_reconcile("invoices", payload, "batch.json", EARLY, db, RULES)
    assert result.quarantined == 1
    assert rev["total_cents"] == 5000 and rev["delta_cents"] == 1000
    assert Analytics(db).summary()["unknown_count"] == 1


def test_sla_round_half_up_and_future_cancellation(db):
    send(db, "orders", dict(BASE, order_status="Cancelled", cancelled_at="2027-01-02",
                            order_value="10.25"))
    assert reconcile(db, RULES)["total_cents"] == 21
    assert reconcile(db, RULES, datetime(2027, 1, 2, tzinfo=UTC))["exception_count"] == 0
