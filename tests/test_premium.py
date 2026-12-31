"""Navigation contract for the landing-first entry point."""
from streamlit.testing.v1 import AppTest

from src.config import ROOT


def test_intro_and_workspace_routes():
    ui = AppTest.from_file(str(ROOT/"premium.py"),default_timeout=30).run()

    def visit(label, page):
        next(b for b in ui.button if b.label == label).click().run()
        assert not ui.exception and not ui.error
        assert ui.session_state.page == page

    assert ui.session_state.welcome
    visit("Explore Interactive Demo",0)
    demo = ui.session_state.Demo_path
    assert any("$731.01" in element.proto.body for element in ui.get("html"))
    visit("Investigate",1)
    assert ui.selectbox(key="case_picker").value == "BILL:INV-DUP:DUPLICATE_CHARGE"
    visit("Communications",4)
    visit("Shipment Explorer",2)
    visit("Data & Integrations",3)
    visit("Failure Simulation",7)
    visit("Recovery",5)
    visit("Audit History",6)
    visit("Reports",9)
    visit("Ops Assistant",8)
    visit("Overview",0)
    visit("SwiftShip",0)
    assert ui.session_state.welcome
    visit("Import Your Data",3)
    assert ui.session_state.Custom_path != demo and ui.file_uploader
    visit("Explore demo workspace",0)
    assert ui.session_state.Demo_path == demo
    visit("Reset demo",0)
    visit("Confirm reset",0)
    assert ui.session_state.Demo_path != demo
