"""End-to-end Streamlit interactions using session-owned temporary stores."""

from datetime import date
import json

from streamlit.testing.v1 import AppTest

from src.config import ROOT
from src.db import connection
from src.analytics import Analytics, Scope
from src.diagnosis import usd, diagnosis
from src.communications import draft


def start():
    ui = AppTest.from_file(str(ROOT / "workspace.py"), default_timeout=30).run()
    assert not ui.error and not ui.exception
    return ui


def click(ui, label):
    next(b for b in ui.button if b.label == label).click().run()
    assert not ui.error and not ui.exception


def html(ui):
    return " ".join(h.proto.body for h in ui.get("html"))


def test_kpis_filters_and_navigation():
    ui = start()
    snapshot = json.loads((ROOT / "docs/executive_snapshot.json").read_text(encoding="utf-8"))["summary"]
    for value in (usd(snapshot["total_risk_cents"]),usd(snapshot["identified_overcharge_cents"]),
                  snapshot["sla"]["percent"]+"%",str(snapshot["quarantine_open_count"])):
        assert f"<b>{value}</b>" in html(ui)
    ui.selectbox(key="pick_carrier").select("C04").run()
    with connection(ui.session_state.Demo_path) as db:
        assert usd(Analytics(db).summary(Scope(carrier="C04"))["total_risk_cents"]) in html(ui)
    click(ui,"Exception Workbench")
    assert ui.session_state.carrier == "C04"
    click(ui,"Reset")
    ui.selectbox(key="case_picker").select("SLA:ORD-004").run()
    assert all(v in html(ui) for v in ("ERP order","Tracking","Billing","INV-004","E-004-3"))
    assert "one-time penalty" in ui.info[0].value
    click(ui,"Inspect shipment")
    assert ui.selectbox[0].value == "ORD-004"
    assert "Overdue" in html(ui) and "Stalled" in html(ui)


def test_search_orphan_and_quality():
    ui = start()
    click(ui,"Exception Workbench")
    ui.text_input(key="search").input("E-ORPHAN").run()
    assert "ERP evidence unavailable" in str([w.value for w in ui.warning])
    ui.text_input(key="search").input("NO-MATCH").run()
    assert "No matching" in ui.info[0].value
    click(ui,"Data Hub")
    ui.radio[0].set_value("Quality").run()
    assert len(ui.selectbox(key="quality_id").options) == 8
    assert "BAD-FX" in ui.code[0].value
    ui.radio[0].set_value("History").run()
    assert not ui.exception and len(ui.dataframe) >= 3


def test_dashboard_drilldown():
    ui = start()
    click(ui,"Billing overcharges")
    assert len(ui.selectbox(key="case_picker").options) == 5
    click(ui,"Review communication")
    assert "INV-DUP" in ui.code[0].value
    click(ui,"Command Center")
    assert "$291.01" in html(ui)
    click(ui,"Reset")
    click(ui,"SLA breach rate")
    assert len(ui.selectbox(key="case_picker").options) == 3
    click(ui,"Command Center")
    click(ui,"Open quarantine")
    assert ui.radio[0].value == "Quality"


def test_drafts_and_diagnoses():
    ui = start()
    with connection(ui.session_state.Demo_path) as db:
        a = Analytics(db)
        for bundle in a.top_cases():
            text = diagnosis(bundle)
            assert all(v in text for v in (bundle["order"]["promised_at"],bundle["case"]["exception_id"],
                       usd(bundle["case"]["allocated_cents"]),bundle["invoices"][0]["invoice_id"]))
        for case in a.exceptions():
            if case["type"] == "ORPHAN_CONFLICT":
                continue
            message = draft(a.evidence(case["exception_id"]))
            assert case["order_id"] in message and a.revision["cutoff"] in message
            if case["type"] == "BILLING_OVERCHARGE":
                assert case["facts"]["record"] in message and usd(case["allocated_cents"]) in message
            else:
                assert "$" not in message and "contract" not in message and "penalty" not in message
    click(ui,"Communications")
    assert "INV-DUP" in ui.code[0].value and "INV-012" in ui.code[0].value
    ui.radio[0].set_value("Customer update").run()
    assert "ORD-002" in ui.code[0].value and "$" not in ui.code[0].value


def test_isolation_cutoff_reset():
    first, second = start(), start()
    old = first.session_state.Demo_path
    assert old != second.session_state.Demo_path
    first.date_input[0].set_value(date(2026,12,29))
    click(first,"Reconcile")
    assert "No shipment data loaded" == first.subheader[0].value
    assert "$731.01" in html(second.run())
    click(first,"Reset demo")
    assert first.session_state.Demo_path == old
    click(first,"Confirm reset")
    assert first.session_state.Demo_path != old and "$731.01" in html(first)
    assert not first.exception


def initialize_custom(ui):
    for i,name in enumerate(("orders.csv","tracking.json","invoices.csv")):
        ui.file_uploader[i].upload(name,(ROOT/"data/clean"/name).read_bytes()).run()
    click(ui,"Validate All Files")
    with connection(ui.session_state.Custom_path) as db:
        assert db.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0]==0
    click(ui,"Commit & Reconcile")


def test_custom_import_and_repeat():
    ui = start()
    click(ui,"Data Hub")
    click(ui,"Open custom imports")
    path = ui.session_state.Custom_path
    assert path != ui.session_state.Demo_path
    initialize_custom(ui)
    for source, name in [("orders","orders.csv"),("tracking","tracking.json"),("invoices","invoices.csv")]:
        ui.radio[1].set_value(source).run()
        with connection(path) as db:
            count = db.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0]
        ui.file_uploader[0].upload(name,(ROOT / "data/clean" / name).read_bytes()+b"\n").run()
        with connection(path) as db:
            assert db.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0] == count
        click(ui,"Commit import")
        click(ui,"Record retry")
        with connection(path) as db:
            assert db.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0] == count+1
    click(ui,"Command Center")
    assert "$0.00" in html(ui) and "0.00%" in html(ui)
    click(ui,"Explore demo workspace")
    assert "$731.01" in html(ui)


def test_rejected_upload_and_raw_bytes():
    ui = start()
    click(ui,"Data Hub")
    click(ui,"Open custom imports")
    initialize_custom(ui)
    ui.file_uploader[0].upload("broken.json",b"[{").run()
    assert ui.warning and "File rejected" in ui.warning[0].value
    click(ui,"Commit import")
    ui.radio[0].set_value("Quality").run()
    assert ui.code[0].value == "[{"
