"""Fixed, repeat-safe feed incidents for an independent simulation workspace."""

from datetime import datetime, timedelta
import json

from src.analytics import Analytics
from src.db import write
from src.ingestion.pipeline import ingest
from src.ingestion.validation import utc
from src.operations import comparison
from src.reconciliation.engine import reconcile
from src.workflows import audit
from src.seed import seed


def create_lab(db, rules):
    """Only an unused, initialized database can become a simulation workspace."""
    if db.execute("SELECT 1 FROM ingestion_batches UNION ALL SELECT 1 FROM revisions").fetchone():
        raise ValueError("Simulation requires a fresh workspace.")
    if any(r.error for r in seed(db, rules)):
        raise ValueError("Simulation seed failed.")
    reconcile(db, rules, trigger="Simulation baseline")
    db.execute("CREATE TABLE simulation_workspace (id INTEGER PRIMARY KEY) STRICT")

SCENARIOS = {
    "Duplicate webhook": "Ignore the retransmitted event and preserve the original delivery.",
    "Conflicting event ID": "Quarantine a changed status and flag the ID collision.",
    "Late-arriving event": "Accept the older scan without reversing delivery.",
    "Renamed ERP column": "Map promised_delivery_date to the delivery deadline and assess the overdue order.",
    "Invalid timestamp": "Retain the invalid occurrence in quarantine for correction.",
    "Duplicate freight": "Accept a distinct invoice and flag its full additional freight charge.",
    "Tracking orphan": "Retain the unmatched event with unknown impact.",
    "Unsupported invoice": "Treat unverified freight as potential exposure.",
    "Quarantine surge": "Add five rejected timestamps and reassess the workspace backlog.",
}


def scenario(name: str, cutoff: datetime) -> tuple[str, dict | list[dict]]:
    received = utc(cutoff)
    event = dict(event_id="E-016-1", order_id="ORD-016", carrier_code="C04", status="PickedUp",
                 occurred_at="2026-12-05 08:00:00", received_at=received)
    bill = dict(invoice_id="SIM-FREIGHT-01", order_id="ORD-016", shipment_id="S-016", carrier_code="C04",
                charge_type="Freight", amount="135.25", currency="USD", billing_status="Issued", issued_at=received)
    if name == "Renamed ERP column":
        return "orders", dict(order_id="SIM-ERP-01", shipment_id="SIM-S-01", customer_id="SIM-C-01",
            customer_name="Demo Orchard", customer_tier="Standard", carrier_code="C02", order_value="1250",
            contracted_rate="85", currency="USD", created_at=utc(cutoff-timedelta(days=4)),
            promised_delivery_date=utc(cutoff-timedelta(hours=6)), order_status="Active")
    if name == "Quarantine surge":
        return "tracking", [dict(event,event_id=f"SIM-SURGE-{i}",occurred_at="invalid") for i in range(1,6)]
    if name == "Duplicate freight":
        return "invoices", bill
    if name == "Unsupported invoice":
        return "invoices", dict(bill, invoice_id="SIM-UNMATCHED-01", order_id="SIM-MISSING-02",
                                shipment_id="SIM-S-02", amount="72.80")
    variants = {
        "Duplicate webhook": event,
        "Conflicting event ID": dict(event,status="Delayed"),
        "Late-arriving event": dict(event,event_id="SIM-LATE-01",status="InTransit",occurred_at="2026-12-12T12:30:00Z"),
        "Invalid timestamp": dict(event,event_id="SIM-BAD-01",occurred_at="not-a-date"),
        "Tracking orphan": dict(event,event_id="SIM-ORPHAN-01",order_id="SIM-MISSING-01"),
    }
    return "tracking", variants[name]


def simulate(db, rules, name: str) -> dict:
    """Use one deterministic file per scenario at the baseline cutoff."""
    with write(db):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_workspace'").fetchone():
            raise ValueError("Switch to a separate simulation workspace first.")
        before = Analytics(db)
        cutoff = datetime.fromisoformat(before.revision["cutoff"])
        if cutoff != rules.as_of:
            raise ValueError("Restore the default cutoff before simulation.")
        source, row = scenario(name, cutoff)
        records = row if isinstance(row,list) else [row]
        payload = json.dumps(records,sort_keys=True).encode()
        batch = ingest(source,payload,f"simulation-{source}.json",cutoff,db,rules,join=True)
        reconcile(db,rules,cutoff,join=True,trigger=f"Simulation · {name}")
        result = comparison(before,Analytics(db),batch)
        result.update(records=[r.get("event_id") or r.get("invoice_id") or r["order_id"] for r in records],
                      scenario=name, evidence=batch.batch_id, source=source)
        audit(db,"simulation",result["records"][0],"SIMULATION_REPEAT" if batch.repeated else "SIMULATE",
              str(result["before"]["revision"]),str(result["revision"]),name,result)
        return result


def receipt_clock(db, rules, stale: bool) -> dict:
    """Explicitly change only the isolated workspace reporting time."""
    with write(db):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='simulation_workspace'").fetchone():
            raise ValueError("Simulation workspace required.")
        before = Analytics(db).revision
        target = rules.as_of + timedelta(hours=rules.receipt_hours+1) if stale else rules.as_of
        after = reconcile(db,rules,target,join=True,trigger="Simulation receipt clock")
        if before["revision"] != after["revision"]:
            audit(db,"simulation","receipt-clock","CLOCK_CHANGE",before["cutoff"],after["cutoff"],
                  "Simulated cutoff changed",dict(revision=after["revision"],previous=before["revision"]))
        return after
