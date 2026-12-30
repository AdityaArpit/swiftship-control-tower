from sqlite3 import IntegrityError

import pytest


def test_orphan_and_immutable_evidence(db):
    db.execute("INSERT INTO ingestion_batches(batch_id,source,fingerprint,filename,received_at,"
               "processed_at,status) VALUES ('b','tracking','hash','test','t','t','OK')")
    db.execute("INSERT INTO raw_records VALUES ('r','b',1,'tracking','{}','h','e','ACCEPTED',NULL)")
    db.execute("INSERT INTO tracking_events(event_id,raw_id,order_id,carrier_code,status,occurred_at,"
               "received_at) VALUES ('e','r','missing','C01','Delayed','t','t')")
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(IntegrityError, match="append-only"):
        db.execute("DELETE FROM raw_records")
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        db.execute("UPDATE tracking_events SET raw_id='missing'")


def test_transaction_rollback(db):
    sql = "INSERT INTO audit_log VALUES ('1','case','x','test','actor',NULL,NULL,NULL,'t','{}')"
    with pytest.raises(IntegrityError, match="UNIQUE"):
        with db:
            db.execute(sql)
            db.execute(sql)
    assert not db.execute("SELECT * FROM audit_log").fetchall()


def test_unique_integer_and_unknown_impacts(db):
    db.execute("INSERT INTO exceptions VALUES ('x','ORPHAN_CONFLICT','ORPHAN',NULL,NULL,NULL,"
               "'high','PRESENT','OPEN','t','t','{}','{}','IT','Verify','demo-v1')")
    sql = "INSERT INTO financial_impacts VALUES (?,'x',NULL,NULL,'ORPHAN_CONFLICT',?,?,'verify',1,'{}')"
    db.execute(sql, ("UNKNOWN:x", None, "UNKNOWN"))
    db.execute(sql, ("FREIGHT:i", 123, "POTENTIAL"))
    for args in [("FREIGHT:i", 123, "POTENTIAL"), ("y", 1.5, "POTENTIAL"),
                 ("z", 0, "UNKNOWN"), ("a", None, "POTENTIAL"), ("b", -1, "POTENTIAL")]:
        with pytest.raises(IntegrityError):
            db.execute(sql, args)
    assert tuple(db.execute("SELECT sum(amount_cents),count(*) FROM financial_impacts").fetchone()) == (123, 2)
