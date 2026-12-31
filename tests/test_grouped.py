"""Three-source staging, stale review rejection and transaction rollback."""
from dataclasses import replace
import sqlite3

import pytest
from streamlit.testing.v1 import AppTest

from src.analytics import Analytics
from src.config import ROOT,load_rules
from src.ingestion.grouped import Upload,validate,commit_group
from src.reconciliation.engine import reconcile

R = load_rules()


def files():
    return {p.stem:Upload(p.name,p.read_bytes()) for p in (ROOT/"data/raw").iterdir()
            if p.name in ("orders.csv","tracking.json","invoices.csv")}


def test_group_totals_and_repeat(db):
    reconcile(db,R)
    inputs = files()
    before = db.total_changes
    review = validate(db,R,R.as_of,inputs)
    assert db.total_changes==before
    assert [sum(getattr(r,k) for r in review.results.values()) for k in
            ("input_count","accepted","duplicates","quarantined")]==[504,493,3,8]
    after = commit_group(db,R,R.as_of,inputs,review)
    assert after["revision"]==2
    summary = Analytics(db).summary()
    assert (summary["total_risk_cents"],summary["identified_overcharge_cents"],summary["exception_count"],
            summary["sla"]["percent"],summary["quarantine_open_count"])==(73101,29101,15,"4.05",8)
    with pytest.raises(ValueError):
        commit_group(db,R,R.as_of,inputs,review)
    retry = validate(db,R,R.as_of,inputs)
    assert all(r.repeated for r in retry.results.values())
    assert commit_group(db,R,R.as_of,inputs,retry)==after
    assert db.execute("SELECT count(*) FROM raw_records").fetchone()[0]==504
    assert db.execute("SELECT count(*) FROM ingestion_attempts").fetchone()[0]==6


def test_replaced_and_broken(db):
    reconcile(db,R)
    inputs = files()
    review = validate(db,R,R.as_of,inputs)
    inputs["tracking"] = Upload("tracking.json",b"[{")
    failed = validate(db,R,R.as_of,inputs)
    assert failed.results["tracking"].error and not failed.valid
    for stale in (review,replace(review,files=inputs),failed):
        with pytest.raises(ValueError):
            commit_group(db,R,R.as_of,inputs,stale)
    assert db.execute("SELECT count(*) FROM ingestion_batches").fetchone()[0]==0


def test_abort_during_third_file(db):
    reconcile(db,R)
    inputs = files()
    review = validate(db,R,R.as_of,inputs)
    db.execute("""CREATE TEMP TRIGGER reject_third BEFORE INSERT ON ingestion_batches
        WHEN NEW.source='invoices' BEGIN SELECT RAISE(ABORT,'forced failure'); END""")
    with pytest.raises(sqlite3.IntegrityError,match="forced failure"):
        commit_group(db,R,R.as_of,inputs,review)
    for table in ("raw_records","ingestion_batches","ingestion_attempts","quarantine","audit_log","orders"):
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]==0
    assert Analytics(db).revision["revision"]==1


def test_stage_navigation_and_remove():
    ui = AppTest.from_file(str(ROOT/"premium.py"),default_timeout=30).run()
    def click(label):
        next(b for b in ui.button if b.label==label).click().run()
        assert not ui.exception and not ui.error
    click("Import Your Data")
    for i,k in enumerate(("orders","tracking","invoices")):
        f = files()[k]
        ui.file_uploader[i].upload(f.name,f.content).run()
    click("Validate All Files")
    click("Overview")
    click("Data & Integrations")
    assert not next(b for b in ui.button if b.label=="Commit & Reconcile").disabled
    ui.button(key="remove_tracking").click().run()
    assert next(b for b in ui.button if b.label=="Commit & Reconcile").disabled
    assert next(b for b in ui.button if b.label=="Validate All Files").disabled
    assert all(any(name in t.value for t in ui.text) for name in ("orders.csv","invoices.csv"))
