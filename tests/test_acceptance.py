"""Review the premium routes with the real session workspace."""
from streamlit.testing.v1 import AppTest
from src.config import ROOT


def visit(ui,label):
    next(b for b in ui.button if b.label==label).click().run()
    assert not ui.exception and not ui.error


def test_email_selection_and_edit_isolation():
    ui = AppTest.from_file(str(ROOT/"premium.py"),default_timeout=30).run()
    for label in ("Explore Interactive Demo","Exceptions","Review Email Draft"):
        visit(ui,label)
    assert "INV-DUP" in ui.text_area[0].value
    ui.text_area[0].input("Private billing & finance #1")
    visit(ui,"Apply edits")
    assert "Private billing" in ui.code[0].value
    assert any("%26%20finance%20%231" in h.proto.body for h in ui.get("html"))
    visit(ui,"Exceptions")
    ui.selectbox(key="case_picker").select("SLA:ORD-002").run()
    visit(ui,"Review Email Draft")
    assert ui.radio[0].value=="Customer update"
    assert "ORD-002" in ui.code[0].value
    assert "Private billing" not in ui.code[0].value and "$" not in ui.code[0].value


def test_import_progress_and_empty_reports():
    ui = AppTest.from_file(str(ROOT/"premium.py"),default_timeout=30).run()
    visit(ui,"Import Your Data")
    visit(ui,"Reports")
    assert not ui.metric and not ui.get("download_button")
    visit(ui,"Import Data")
    for name in ("orders.csv","tracking.json","invoices.csv"):
        assert not any(b.label=="View Results" for b in ui.button)
        ui.radio[1].set_value(name.split(".")[0]).run()
        ui.file_uploader[0].upload(name,(ROOT/"data/clean"/name).read_bytes()).run()
        visit(ui,"Commit import")
    visit(ui,"View Results")
    assert ui.session_state.workspace=="Custom"
    assert any("$0.00" in h.proto.body for h in ui.get("html"))
