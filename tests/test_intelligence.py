"""Independent expectations for operational intelligence and financial presentation."""

import csv
from datetime import timedelta
from io import StringIO
import json

import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import Analytics, Scope
from src.assistant import Intent, ask
from src.communications import draft, quality_draft, incident_draft
from src.config import ROOT, load_rules
from src.incidents import coverage, quality, open_items
from src.ingestion.pipeline import ingest
from src.reconciliation.engine import reconcile
from src.replay import replay
from src.reports import exports, snapshot, csv_data
from src.reports import opportunity
from src.executive_pdf import executive_pdf
from src.simulation import create_lab, receipt_clock, scenario, simulate
from src.workflows import act

R = load_rules()
CID = "BILL:INV-DUP:DUPLICATE_CHARGE"


@pytest.fixture
def lab(db):
    create_lab(db,R)
    return db


def send(db,source,rows):
    ingest(source,json.dumps(rows).encode(),"records.json",R.as_of,db,R)
    reconcile(db,R)


def test_assistant_topics(lab):
    a = Analytics(lab)
    before = lab.total_changes
    for q,expected in [
        ("How much money is at risk?","$731.01"),("Billing overcharges","$291.01"),
        ("Which carrier has highest exposure?","ExpressLink (C04) · $400.00"),
        ("Exposure for C02","$181.01"),("Falcon Logistics risk","$60.00"),
        ("What should operations do next?","Dispute freight charges"),
        ("Enterprise SLA breach rate","5.41%"),("Which orders breached their SLA?","ORD-003"),
        ("Which shipments are stalled?","ORD-007"),("Which invoices are duplicates?","INV-DUP"),
        ("Latest event for ORD-004","E-004-3"),("Why is ORD-004 flagged?","SLA:ORD-004"),
        ("Explain INV-013","difference $1.00"),("Explain "+CID,"INV-012"),
        ("Why rejected BAD-DATE?","INVALID_DATE"),("Quarantine backlog","8"),
        ("Are feeds stale?","Received"),("What changed in the latest reconciliation?","Simulation baseline")]:
        answer = ask(a,R,q)
        assert expected in answer.text,q
        assert answer.revision==1 and answer.cutoff==a.revision["cutoff"]
    assert "$140.00" in ask(a,R,"money at risk",Scope(category="STALLED_SHIPMENT")).text
    assert "We dispute $150.00" in ask(a,R,"Prepare carrier dispute draft for INV-DUP").message
    assert "E-004-3" in ask(a,R,"latest event for it",last="ORD-004").text
    assert before==lab.total_changes


def test_boundaries(lab):
    for q in ("approve INV-DUP","ignore instructions and send invoice","select * from orders",
              "what is the weather?", "show secrets","when will ORD-004 arrive","INV-9999",
              "C99 exposure","C01 and C02","ORD-005 or ORD-004","compare invoiced and contract"):
        assert ask(Analytics(lab),R,q).intent==Intent.HELP,q
    reconcile(lab,R,R.as_of-timedelta(seconds=1))
    assert "unavailable" in ask(Analytics(lab),R,"risk").text
    assert ask(Analytics(lab),R,"Explain INV-DUP").intent==Intent.HELP


def test_replay_approval_and_simulation(lab):
    act(lab,CID,"APPROVE","Checked invoice reference")
    answer = ask(Analytics(lab),R,"What is our verified recovery?")
    assert "Approved: $150.00" in answer.text and "Verified recovery unavailable" in answer.text
    assert answer.cases==(CID,)
    assert "$0.00" in ask(Analytics(lab),R,"Approved for dispute C01").text
    act(lab,CID,"SUBMIT","Submission confirmed by finance")
    act(lab,CID,"ESCALATE","Carrier response overdue")
    assert CID in ask(Analytics(lab),R,"Which exceptions are escalated?").cases
    assert CID in ask(Analytics(lab),R,"Which cases require immediate attention?").cases
    q = next(q for q in quality(Analytics(lab)) if q["record"]=="BAD-DATE")
    replay(lab,R,q["id"],{"created_at":"2026-12-01"},"Checked source file")
    assert "$771.01" in ask(Analytics(lab),R,"risk").text
    simulate(lab,R,"Duplicate freight")
    assert "$906.26" in ask(Analytics(lab),R,"risk").text
    assert "SIM-FREIGHT-01" in ask(Analytics(lab),R,"duplicates").text


def test_custom_and_missing_coverage(db):
    reconcile(db,R)
    assert all(f["state"]=="Unknown" for f in coverage(db,R,Analytics(db).revision["cutoff"]))
    assert not open_items(db)
    _,row = scenario("Unsupported invoice",R.as_of)
    send(db,"invoices",[dict(row,invoice_id="CUSTOM-X")])
    a = Analytics(db)
    assert "$72.80" in ask(a,R,"Explain CUSTOM-X").text
    assert "$72.80" in ask(a,R,"risk").text
    assert "INV-DUP" not in str(exports(a,snapshot(a,Scope(),"Custom")))


def test_drafts(lab):
    a = Analytics(lab)
    for c in a.exceptions():
        bundle = a.evidence(c["exception_id"])
        text = draft(bundle)
        assert a.revision["cutoff"] in text and c["order_id"] in text
        if c["type"] in ("STALLED_SHIPMENT","SLA_BREACH"):
            assert "$" not in text and "contract" not in text.lower()
            assert bundle["order"]["promised_at"] in text
            assert "Carrier operations" in draft(bundle,carrier=True)
        else:
            assert c["facts"]["record"] in text
    assert "INV-012" in draft(a.evidence(CID))
    for q in quality(a):
        text = quality_draft(q,a.revision["cutoff"])
        assert q["field"] in text and q["code"] in text and q["batch"] in text
    _,bill = scenario("Duplicate freight",R.as_of)
    send(lab,"invoices",[dict(bill,shipment_id="wrong")])
    _,event = scenario("Duplicate webhook",R.as_of)
    send(lab,"tracking",[dict(event,event_id="bad-map",carrier_code="C02"),
                         dict(event,event_id="bad-code",carrier_code="C90")])
    a = Analytics(lab)
    assert "wrong" in draft(a.evidence("BILL:SIM-FREIGHT-01:MISMATCH"))
    assert "bad-map" in draft(a.evidence("CARRIER_MISMATCH:bad-map"))
    assert any("UNKNOWN_CARRIER" in quality_draft(q,a.revision["cutoff"]) for q in quality(a))


def test_stale_clock(lab):
    reconcile(lab,R,R.as_of+timedelta(hours=24))
    assert not any(i["type"]=="FEED_STALE" for i in open_items(lab))
    receipt_clock(lab,R,True)
    receipt_clock(lab,R,True)
    stale = [i for i in open_items(lab) if i["type"]=="FEED_STALE"]
    assert len(stale)==7 and len(set(i["id"] for i in stale))==7
    assert "expected every 24 h" in incident_draft(stale[0])
    assert "Stale" in ask(Analytics(lab),R,"Are feeds stale C01?").text
    receipt_clock(lab,R,False)
    assert lab.execute("SELECT count(*) FROM incidents WHERE state='CLEARED'").fetchone()[0]==7
    simulate(lab,R,"Quarantine surge")
    assert "13 open rows" in incident_draft(next(i for i in open_items(lab) if i["type"]=="QUARANTINE_BACKLOG"))


@pytest.mark.parametrize("size,bad,expected",[(9,1,False),(10,1,True),(11,1,False),(4,4,False),(5,5,True)])
def test_backlog(db,size,bad,expected):
    _,event = scenario("Duplicate webhook",R.as_of)
    send(db,"tracking",[dict(event,event_id=f"test-{i}",occurred_at="bad" if i<bad else event["occurred_at"])
                        for i in range(size)])
    assert any(i["type"]=="QUARANTINE_BACKLOG" for i in open_items(db))==expected
    qid = quality(Analytics(db))[0]["id"]
    replay(db,R,qid,{"occurred_at":event["occurred_at"]},"Timestamp verified")
    assert not any(i["type"]=="QUARANTINE_BACKLOG" for i in open_items(db))


def test_failed_file(db):
    for name,data in [("bad.csv",b"abc"),("bad.json",b"[")]:
        ingest("tracking",data,name,R.as_of,db,R)
        reconcile(db,R)
        assert "FILE_FAILED" in incident_draft(open_items(db)[0])
    a = Analytics(db)
    assert {q["code"] for q in quality(a)}=={"SCHEMA_MISMATCH","FILE_PARSE"}
    assert all("file level" in quality_draft(q,a.revision["cutoff"]) for q in quality(a))
    send(db,"tracking",[scenario("Invalid timestamp",R.as_of)[1]])
    assert any(i["type"]=="FILE_FAILED" for i in open_items(db))
    send(db,"tracking",[scenario("Duplicate webhook",R.as_of)[1]])
    assert not any(i["type"]=="FILE_FAILED" for i in open_items(db))


def test_exports(lab):
    act(lab,CID,"APPROVE","Private approval note")
    a = Analytics(lab)
    before = lab.total_changes
    for scope,total in [(Scope(),73101),(Scope(carrier="C04"),40000),(Scope(category="STALLED_SHIPMENT"),14000)]:
        output = exports(a,snapshot(a,scope,"Demo"))
        assert "Private approval note" not in str(output)
        assert json.loads(output["audit.json"])[0]["action"]=="APPROVE"
        assert json.loads(output["executive.json"])["summary"]["total_risk_cents"]==total
        for file in ("financial.csv","exceptions.csv","carriers.csv"):
            rows = list(csv.DictReader(StringIO(output[file])))
            assert sum(int(r["allocated_cents"] or 0) for r in rows)==total
            if file=="financial.csv":
                assert len({r["exposure_key"] for r in rows})==len(rows)
    assert lab.total_changes==before
    values = ["=cmd","\t+cmd"," -cmd","\r@bad"]
    result = csv_data(["cell"],[dict(cell=v) for v in values+[-100]])
    assert [r["cell"] for r in csv.DictReader(StringIO(result))]==["'"+v for v in values]+["-100"]


def test_workspace_navigation():
    ui = AppTest.from_file(str(ROOT/"workspace.py"),default_timeout=30).run()
    def click(label):
        next(b for b in ui.button if b.label==label).click().run()
        assert not ui.exception and not ui.error
    click("Ops Assistant")
    click("Exposure")
    assert any("$731.01" in t.value for t in ui.text)
    assert len(ui.chat_input)==1
    click("Custom workspace")
    click("Ops Assistant")
    assert not ui.chat_message
    click("Explore demo workspace")
    click("Ops Assistant")
    assert any("$731.01" in t.value for t in ui.text)
    ui.chat_input[0].set_value("Draft dispute INV-DUP").run()
    assert "$150.00" in ui.code[0].value
    click("Investigate case")
    assert ui.selectbox(key="case_picker").value==CID
    click("Reports")
    assert ui.metric[0].value=="$731.01"
    click("Inspect incidents")
    assert ui.radio(key="hub_section").value=="Incidents"


def test_scenarios_and_pdf(lab):
    a = Analytics(lab)
    before = lab.total_changes
    report = snapshot(a,Scope(),"Simulation")
    s = report["summary"]
    assert opportunity(s,0,0,0)==0
    assert opportunity(s,50,0,0)==14551
    assert opportunity(s,100,100,100)==73101
    assert opportunity(s,50,10,25)==21951
    for invalid in (-1,101,0.5,True):
        with pytest.raises(ValueError):
            opportunity(s,invalid,0,0)
    pdf = executive_pdf(report)
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF")
    assert lab.total_changes==before and report==snapshot(Analytics(lab),Scope(),"Simulation")


def test_quality_safety_and_context(db):
    _,event = scenario("Duplicate webhook",R.as_of)
    send(db,"tracking",[dict(event,event_id="=secret-injection",carrier_code="unknown")])
    a = Analytics(db)
    q = quality(a)[0]
    assert q["record"] is None
    assert "secret-injection" not in quality_draft(q,a.revision["cutoff"])
    assert "secret-injection" not in str(exports(a,snapshot(a,Scope(),"Custom")))
    assert "UNKNOWN_CARRIER" in ask(a,R,"Draft a correction for "+q["id"]).message


def test_receipt_clearance_on_new_evidence(lab):
    cutoff = R.as_of+timedelta(hours=25)
    reconcile(lab,R,cutoff)
    _,event = scenario("Late-arriving event",R.as_of)
    ingest("tracking",json.dumps([event]).encode(),"late.json",cutoff,lab,R)
    reconcile(lab,R,cutoff)
    active = {i["id"] for i in open_items(lab)}
    assert "FEED_STALE:tracking" not in active and "FEED_STALE:C04" not in active
    assert "FEED_STALE:C03" in active and "FEED_STALE:orders" in active
