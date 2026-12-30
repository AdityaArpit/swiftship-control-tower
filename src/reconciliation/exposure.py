"""Allocate each known amount to a single primary case and retain related cases."""

from src.config import Rules
from . import billing, shipping

ACTIONS = {
    "billing": ("Dispute freight charges", "Finance", "Verify the contract and request corrected invoices."),
    "sla": ("Investigate SLA breaches", "Operations", "Review promised and actual times and escalate overdue orders."),
    "recovery": ("Trace stalled shipments", "Operations", "Request a current carrier scan and confirm shipment status."),
    "data": ("Verify unmatched and conflicting records", "Integration support", "Check source mappings and request corrected evidence."),
}


def evaluate(snapshot: dict, rules: Rules, cutoff: str) -> tuple[dict, dict]:
    cases, impacts = {}, {}
    for oid, group in snapshot["shipments"].items():
        order = group["order"]
        state = group["state"] = shipping.assess(group, cutoff, rules)
        refs = [r["raw_id"] for r in ([order] if order else []) + group["tracking"] + group["invoices"]]

        def add(cid, category, subtype, reason, record, source, action="data", key=None,
                amount=None, kind="UNKNOWN", calc=None, extra=None):
            key = key or f"UNKNOWN:{cid}"
            carrier = source["carrier_code"]
            tier = order["customer_tier"] if order else None
            title, owner, step = ACTIONS[action]
            evidence = refs + (extra or [])
            if cid in cases:
                raise ValueError(f"Duplicate case {cid}")
            if key not in impacts:
                impacts[key] = dict(exposure_key=key, primary_exception_id=cid, carrier_code=carrier,
                                    tier=tier, category=category, amount_cents=amount, component_class=kind,
                                    primary_action=action, active=1, calculation=dict(
                                        **(calc or {"formula": "No independently attributable charge or penalty"}),
                                        reason=reason, rule_version=rules.version, raw_ids=evidence, associated=[cid],
                                        origin=record, order_id=oid))
            else:
                if category != "STALLED_SHIPMENT" or impacts[key]["component_class"] != "INCURRED_PENALTY":
                    raise ValueError(f"Duplicate allocation {key}")
                impacts[key]["calculation"]["associated"].append(cid)
            cases[cid] = dict(exception_id=cid, type=category, subtype=subtype, order_id=oid,
                              carrier_code=carrier, tier=tier, severity="High" if tier == "Enterprise" or
                              subtype == "STATUS_CONFLICT" else "Review", suggested_owner=owner,
                              suggested_action=step, rule_version=rules.version, evidence=evidence,
                              facts=dict(record=record, reason=reason, cutoff=cutoff, key=key,
                                         action=action, title=title, state=state))

        for event in group["tracking"]:
            if not order or event["carrier_code"] != order["carrier_code"]:
                code = "ORPHAN_TRACK" if not order else "CARRIER_MISMATCH"
                add(f"{code}:{event['event_id']}", "ORPHAN_CONFLICT", code,
                    "No corresponding ERP order" if not order else "Tracking carrier differs from ERP",
                    event["event_id"], event)
        if state["status_conflict"]:
            add(f"STATUS:{oid}", "ORPHAN_CONFLICT", "STATUS_CONFLICT", state["status_conflict"], oid, order)
        for clash in group["collisions"]:
            add(f"ID:{clash['source']}:{clash['rejected']}", "ORPHAN_CONFLICT", "ID_CONFLICT",
                clash["reason"], clash["record"], order or next(r for r in group["tracking"] + group["invoices"]
                if r["raw_id"] == clash["accepted"]), extra=[clash["rejected"]])
        if state["breached"] or state["stalled"]:
            cents, calc = shipping.penalty(order, rules)
            if state["breached"]:
                late = state["actual_delivery"] is not None
                add(f"SLA:{oid}", "SLA_BREACH", "LATE" if late else "OVERDUE",
                    "Delivered after the promise" if late else "Promise passed without verified delivery",
                    oid, order, "sla", f"SLA:{oid}", cents, "INCURRED_PENALTY", calc)
            if state["stalled"]:
                add(f"STALL:{oid}", "STALLED_SHIPMENT", "STALLED",
                    f"No credible update for more than {rules.stall_hours} hours", oid, order,
                    "recovery", f"SLA:{oid}", cents, "POTENTIAL", calc)
        for bill, code, reason, kind, amount, calc in billing.findings(group, rules):
            iid = bill["invoice_id"]
            disputed = kind == "DISPUTABLE_CHARGE"
            add(f"BILL:{iid}:{code}", "BILLING_OVERCHARGE" if disputed else "ORPHAN_CONFLICT",
                code, reason, iid, bill, "billing" if disputed else "data",
                f"FREIGHT:{iid}" if amount is not None else None, amount, kind, calc)
    return cases, impacts
