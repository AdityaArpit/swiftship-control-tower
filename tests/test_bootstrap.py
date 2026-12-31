import pytest
from streamlit.testing.v1 import AppTest

from scripts.bootstrap_demo import bootstrap
from src.config import ROOT, load_rules
from src.db import connection, initialize


def test_bootstrap_preserves_history(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "local/test.db"
    bootstrap(path)
    with connection(path) as db, db:
        db.execute("INSERT INTO audit_log VALUES ('1','case','x','test','actor',NULL,NULL,NULL,'t','{}')")
    bootstrap(path)
    with connection(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT count(*) FROM config_version").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM audit_log").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM orders").fetchone()[0] == 0


def test_rule_drift(db):
    with pytest.raises(ValueError, match="new version"):
        initialize(db, load_rules().model_copy(update={"stall_hours": 24}))


def test_shell():
    app = AppTest.from_file(str(ROOT / "workspace.py"), default_timeout=30).run()
    assert "Synthetic demo" in app.sidebar.markdown[0].value
    next(b for b in app.button if b.label == "Custom workspace").click().run()
    assert not app.exception and not app.error and not app.metric
    assert app.subheader[0].value == "No shipment data loaded"
    assert "Custom synthetic data" in app.sidebar.markdown[0].value
