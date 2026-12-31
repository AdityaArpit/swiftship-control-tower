"""Operator journeys through the real Streamlit application."""

from streamlit.testing.v1 import AppTest

from src.config import ROOT
from src.db import connection
from src.analytics import Analytics
from src.operations import metrics
from src.workflows import history, recovery


def start():
    return AppTest.from_file(str(ROOT / "workspace.py"),default_timeout=30).run()


def click(ui, name):
    next(b for b in ui.button if b.label == name).click().run()
    assert not ui.error and not ui.exception, [e.value for e in ui.error]


def fill(ui,label,value):
    next(t for t in ui.text_input if label in t.label).input(value).run()
    assert not ui.exception


def test_workflow_register_audit():
    ui = start()
    click(ui,"Exception Workbench")
    ui.text_input[-1].input("Freight evidence reviewed")
    click(ui,"Approve Dispute")
    click(ui,"Recovery Center")
    assert any(m.value == "$150.00" for m in ui.metric)
    with connection(ui.session_state.Demo_path) as db:
        assert recovery(Analytics(db))["submitted"] == 0
    click(ui,"Exception Workbench")
    ui.radio[0].set_value("RESOLVE").run()
    ui.text_input[-1].input("Operations follow-up complete")
    click(ui,"Mark Resolved")
    assert any("still detected" in w.value for w in ui.warning)
    click(ui,"View case history")
    assert "INV-DUP" in ui.text_input(key="audit_target").value
    assert len(ui.dataframe[0].value) == 2
    ui.selectbox(key="audit_action").select("RESOLVE").run()
    assert len(ui.dataframe[0].value) == 1


def test_replay_editor():
    ui = start()
    click(ui,"Open quarantine")
    ui.selectbox(key="quality_id").select(2).run()
    fill(ui,"Corrected","bad-date")
    fill(ui,"Correction basis","Checked ERP evidence")
    next(b for b in ui.button if b.label=="Record failed attempt").click().run()
    assert "INVALID_DATE" in ui.error[0].value and "Attempt logged" in ui.warning[0].value
    fill(ui,"Corrected","2026-12-01")
    click(ui,"Commit replay")
    assert any("Replay committed" in m.value for m in ui.success)
    with connection(ui.session_state.Demo_path) as db:
        assert metrics(Analytics(db))["cents"] == 77101
        assert [r["action"] for r in history(db)] == ["REPLAY","REPLAY_FAILED"]
    click(ui,"Inspect SLA:BAD-DATE")
    assert ui.selectbox(key="case_picker").value == "SLA:BAD-DATE"


def test_simulation_reset_isolation():
    ui = start()
    original = ui.session_state.Demo_path
    click(ui,"Failure Simulation")
    click(ui,"Open simulation workspace")
    lab = ui.session_state.Simulation_path
    ui.selectbox[0].select("Invalid timestamp").run()
    click(ui,"Run simulation")
    click(ui,"Inspect rejection")
    assert "SIM-BAD-01" in ui.code[0].value
    click(ui,"Reset simulation")
    click(ui,"Confirm simulation reset")
    assert ui.session_state.Simulation_path != lab
    click(ui,"Explore demo workspace")
    assert ui.session_state.Demo_path == original
    with connection(original) as db:
        assert metrics(Analytics(db))["cents"] == 73101 and not history(db)
