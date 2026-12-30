"""Gate 4 independent replay, workflow, finance and isolated feed checks."""

import json
import sqlite3

import pytest

from src.analytics import Analytics
from src.config import load_rules
from src.db import connection, initialize
from src.ingestion.pipeline import ingest
from src.operations import metrics
from src.reconciliation.engine import reconcile
from src.replay import check, correction, replay
from src.seed import seed
from src.simulation import create_lab, simulate
from src.workflows import act, history, recovery

RULES = load_rules()
BILL = "BILL:INV-DUP:DUPLICATE_CHARGE"
SLA = "SLA:ORD-004"
BASE = dict(revision=1, exceptions=15, cents=73101, unknown=3, quarantine=8)


@pytest.fixture
def demo(db):
    seed(db,RULES)
    reconcile(db,RULES)
    return db


def rejected(db, record="BAD-DATE"):
    return db.execute("SELECT quarantine_id FROM quarantine JOIN raw_records USING(raw_id) "
                      "WHERE source_record_id=?", (record,)).fetchone()[0]


def test_replay_lifecycle(demo):
    qid = rejected(demo)
    original = correction(demo,qid)
    invalid = {"created_at":"impossible"}
    corrected = {"created_at":"2026-12-01"}
    changes = demo.total_changes
    with pytest.raises(ValueError,match="INVALID_DATE"):
        check(demo,RULES,qid,invalid)
    assert check(demo,RULES,qid,corrected)[1].disposition == "ACCEPTED"
    assert changes == demo.total_changes
    bad = replay(demo,RULES,qid,invalid,"Source validation")
    assert bad["status"] == "FAILED" and "created_at" in bad["error"]
    assert correction(demo,qid) == original
    assert metrics(Analytics(demo)) == BASE
    result = replay(demo,RULES,qid,corrected,"Source date confirmed")
    assert result["before"] == BASE and result["delta"] == 4000
    assert result["after"] == dict(revision=2, exceptions=16, cents=77101, unknown=3, quarantine=7)
    item = correction(demo,qid)
    assert item["status"] == "REPLAYED" and item["original"] == original["original"]
    assert item["reason"] == original["reason"]
    assert item["replacement_raw_id"] == demo.execute(
        "SELECT raw_id FROM orders WHERE order_id='BAD-DATE'").fetchone()[0]
    assert replay(demo,RULES,qid,corrected,"Second attempt")["status"] == "ALREADY_REPLAYED"
    assert [r["action"] for r in history(demo)] == ["REPLAY","REPLAY_FAILED"]
    assert metrics(Analytics(demo)) == result["after"]


@pytest.mark.parametrize("record,changes",[
    ("E-001-1",{"event_id":"new-id"}),("BAD-AMOUNT",{"amount":"120"}),
    ("BAD-FX",{"currency":"USD"}),("BAD-DATE",{"created_at":"2026-12-01","order_value":"1"})])
def test_protected_fields(demo,record,changes):
    qid = rejected(demo,record)
    result = replay(demo,RULES,qid,changes,"Attempted change")
    assert result["status"] == "FAILED"
    assert correction(demo,qid)["status"] == "OPEN"
    assert metrics(Analytics(demo)) == BASE
    assert demo.execute("SELECT status FROM tracking_events WHERE event_id='E-001-1'").fetchone()[0] == "PickedUp"


def test_rollback_including_revision_and_ingestion(demo):
    qid = rejected(demo)
    demo.execute("CREATE TRIGGER reject_write BEFORE INSERT ON audit_log WHEN NEW.action='REPLAY' "
                 "BEGIN SELECT RAISE(ABORT,'simulated outage'); END")
    with pytest.raises(sqlite3.IntegrityError):
        replay(demo,RULES,qid,{"created_at":"2026-12-01"},"Source confirmation")
    assert not demo.in_transaction
    assert metrics(Analytics(demo)) == BASE
    assert correction(demo,qid)["status"] == "OPEN"
    assert demo.execute("SELECT count(*) FROM orders").fetchone()[0] == 80
    assert demo.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0] == 3
    assert demo.execute("SELECT count(*) FROM raw_records").fetchone()[0] == 504
    assert [r["action"] for r in history(demo)] == ["REPLAY_FAILED"]


def test_workflow_and_submission(demo):
    for action, note in [("APPROVE","Invoice pair checked"),("SUBMIT","External record REF-123"),
                         ("ESCALATE","Response overdue"),("RESOLVE","Reviewed by finance")]:
        assert act(demo,BILL,action,note)
        assert not act(demo,BILL,action,note)
        assert reconcile(demo,RULES)["revision"] == 1
    assert len(history(demo,target="INV-DUP")) == 4
    assert history(demo,"APPROVE")[0]["new_state"] == "DISPUTE_APPROVED"
    a = Analytics(demo)
    assert a.cases[BILL]["workflow_state"] == "RESOLVED"
    assert a.summary()["open_count"] == 14 and metrics(a) == BASE
    data = recovery(a)
    assert data["approved"] == data["submitted"] == 15000
    assert data["resolved"] == [BILL] and data["summary"]["verified_recovery_cents"] is None
    assert act(demo,BILL,"REOPEN","Carrier challenges evidence")
    assert not act(demo,BILL,"REOPEN","Repeated click")
    assert Analytics(demo).cases[BILL]["workflow_state"] == "OPEN"
    for sql in ("DELETE FROM audit_log","UPDATE audit_log SET notes='changed'"):
        with pytest.raises(sqlite3.IntegrityError):
            with demo:
                demo.execute(sql)
    assert len(history(demo)) == 5


def test_transitions_and_eligibility(demo):
    with pytest.raises(ValueError):
        act(demo,SLA,"REOPEN","Already open case")
    for action in ("SUBMIT","APPROVE"):
        with pytest.raises(ValueError):
            act(demo,SLA,action,"Must be rejected")
    with pytest.raises(ValueError):
        act(demo,SLA,"ESCALATE"," ")
    assert act(demo,SLA,"ESCALATE","Missing tracking response")
    assert act(demo,SLA,"RESOLVE","Carrier response documented")
    with pytest.raises(ValueError):
        act(demo,SLA,"ESCALATE","Resolved case")
    orphan = "BILL:INV-ORPHAN:ORPHAN_BILL"
    assert act(demo,orphan,"APPROVE","Unsupported charge reviewed")
    assert act(demo,BILL,"ESCALATE","Request contract review")
    assert act(demo,BILL,"APPROVE","Both invoices verified")
    data = recovery(Analytics(demo))
    assert data["approved"] == 21000 and data["submitted"] == 0
    assert data["summary"]["total_risk_cents"] == 73101


def test_replay_reduces_potential_without_claiming_recovery(demo):
    event = dict(order_id="ORD-008", event_id="NEW-SCAN", carrier_code="C04",
                 status="InTransit", occurred_at="invalid")
    ingest("tracking",json.dumps([event]).encode(),"scan.json",RULES.as_of,demo,RULES)
    reconcile(demo,RULES)
    result = replay(demo,RULES,rejected(demo,"NEW-SCAN"),{"occurred_at":"2026-12-30T20:00:00Z"},
                    "Carrier confirmed recent scan")
    assert result["delta"] == -10000 and result["cleared"] == ["STALL:ORD-008"]
    assert result["after"]["cents"] == 63101
    assert recovery(Analytics(demo))["summary"]["verified_recovery_cents"] is None
    assert history(demo, target="NEW-SCAN")[0]["action"] == "REPLAY"


def test_replay_identical_normalized_record(demo):
    event = dict(order_id="ORD-001", event_id="E-001-1", carrier_code="C01",
                 status="PickedUp", occurred_at="invalid")
    ingest("tracking",json.dumps([event]).encode(),"scan.json",RULES.as_of,demo,RULES)
    reconcile(demo,RULES)
    qid = demo.execute("SELECT quarantine_id FROM quarantine JOIN raw_records USING(raw_id) "
                       "WHERE source_record_id='E-001-1' AND code='INVALID_DATE'").fetchone()[0]
    result = replay(demo,RULES,qid,{"occurred_at":"2026-12-05T08:00:00Z"},"Check original pickup")
    assert result["disposition"] == "DUPLICATE" and result["delta"] == 0
    assert demo.execute("SELECT count(*) FROM tracking_events").fetchone()[0] == 313
    assert correction(demo,qid)["status"] == "REPLAYED"


@pytest.mark.parametrize("name,counts,delta,cases,quarantine",[
    ("Duplicate webhook",(0,1,0),0,0,0),
    ("Conflicting event ID",(0,0,1),0,1,1),
    ("Late-arriving event",(1,0,0),0,0,0),
    ("Renamed ERP column",(1,0,0),2500,1,0),
    ("Invalid timestamp",(0,0,1),0,0,1),
    ("Duplicate freight",(1,0,0),13525,1,0),
    ("Tracking orphan",(1,0,0),0,1,0),
    ("Unsupported invoice",(1,0,0),7280,1,0)])
def test_simulation(db,name,counts,delta,cases,quarantine):
    create_lab(db,RULES)
    result = simulate(db,RULES,name)
    assert (result["accepted"],result["duplicates"],result["quarantined"]) == counts
    assert result["before"] == BASE and result["delta"] == delta
    assert result["after"]["exceptions"] == 15+cases
    assert result["after"]["quarantine"] == 8+quarantine
    assert result["after"]["revision"] == 2
    if name=="Renamed ERP column":
        assert Analytics(db).shipment("SIM-ERP-01")["order"]["promised_at"] == "2026-12-30T18:00:00.000000Z"
    repeated = simulate(db,RULES,name)
    assert repeated["repeated"] and repeated["before"] == repeated["after"] == result["after"]
    assert len(history(db,"SIMULATE")) == len(history(db,"SIMULATION_REPEAT")) == 1


def test_isolated_end_to_end(demo):
    with pytest.raises(ValueError):
        simulate(demo,RULES,"Invalid timestamp")
    with pytest.raises(ValueError):
        create_lab(demo,RULES)
    with connection(":memory:") as lab:
        initialize(lab,RULES)
        create_lab(lab,RULES)
        simulate(lab,RULES,"Invalid timestamp")
        qid = rejected(lab,"SIM-BAD-01")
        out = replay(lab,RULES,qid,{"occurred_at":"2026-12-06T12:00:00Z"},"Scan confirmed by source")
        assert out["delta"] == 0 and out["after"]["quarantine"] == 8
        simulate(lab,RULES,"Duplicate freight")
        cid = "BILL:SIM-FREIGHT-01:DUPLICATE_CHARGE"
        act(lab,cid,"APPROVE","Verified primary freight")
        assert recovery(Analytics(lab))["approved"] == 13525
        assert len(history(lab)) == 4
        assert json.loads(history(lab)[0]["metadata_json"])["revision"] == 4
    assert metrics(Analytics(demo)) == BASE and not history(demo)
