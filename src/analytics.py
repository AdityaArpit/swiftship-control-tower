"""Read-only financial services shared by UI, exports and evidence consumers."""

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from src.reconciliation.exposure import ACTIONS


@dataclass(frozen=True)
class Scope:
    carrier: str | None = None
    tier: str | None = None
    category: str | None = None


def matches(value, selected):
    return selected is None or (value or "Unknown") == selected


def rate(rows: list) -> dict:
    eligible = sum(row["state"]["eligible"] for row in rows)
    breached = sum(row["state"]["breached"] for row in rows)
    return dict(numerator=breached, denominator=eligible,
                percent=str((Decimal(100 * breached) / eligible).quantize(Decimal(".01"))) if eligible else None)


def allocation(rows: list) -> dict:
    amounts = [r["allocated_cents"] for r in rows if r["allocated_cents"] is not None]
    return dict(exception_count=len(rows), total_risk_cents=sum(amounts),
                unknown_count=len(rows) - len(amounts), has_quantified=bool(amounts))


def groups(rows, field):
    result = defaultdict(list)
    for row in rows:
        result[row[field] or "Unknown"].append(row)
    return result


def ranking(row):
    value = row["allocated_cents"]
    return value is None, -(value or 0), row["exception_id"]


class Analytics:
    """Read one consistent materialized revision. Refresh after any workspace change."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        current = db.execute("SELECT * FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        if not current:
            raise ValueError("Reconcile the workspace first")
        self.revision = dict(current)
        visible_batches = [r[0] for r in db.execute(
            "SELECT batch_id FROM ingestion_batches WHERE received_at<=? ORDER BY batch_id",
            (current["cutoff"],))]
        if visible_batches != json.loads(current["batches_json"]):
            raise ValueError("New inputs require reconciliation")
        self.snapshot = json.loads(db.execute("SELECT payload FROM current_snapshot").fetchone()[0])
        self.cases = {}
        for row in db.execute("""
            SELECT e.*, f.exposure_key, f.amount_cents, f.primary_exception_id, f.component_class,
                   f.calculation_json FROM exceptions e JOIN exception_impacts x USING(exception_id)
            JOIN financial_impacts f USING(exposure_key)
            WHERE e.detected_state='PRESENT' AND f.active=1
              AND json_extract(e.facts_json,'$.key')=f.exposure_key"""):
            case = dict(row)
            for field in ("facts", "calculation", "evidence"):
                case[field] = json.loads(case.pop(field + "_json"))
            case["action"] = case["facts"]["action"]
            case["shared"] = case["primary_exception_id"] != case["exception_id"]
            case["allocated_cents"] = 0 if case["shared"] else case["amount_cents"]
            self.cases[row["exception_id"]] = case

    def exceptions(self, scope: Scope = Scope()) -> list:
        return sorted((c for c in self.cases.values() if matches(c["carrier_code"], scope.carrier)
                       and matches(c["tier"], scope.tier) and matches(c["type"], scope.category)), key=ranking)

    def top_actions(self, scope: Scope = Scope()) -> list:
        actions = []
        for key, rows in groups(self.exceptions(scope), "action").items():
            title, owner, step = ACTIONS[key]
            actions.append(dict(action=key, title=title, owner=owner, next_step=step, **allocation(rows),
                                carriers=sorted({c["carrier_code"] or "Unknown" for c in rows}),
                                exception_ids=[c["exception_id"] for c in rows]))
        return sorted(actions, key=lambda a: (-a["total_risk_cents"], a["action"]))[:3]

    def summary(self, scope: Scope = Scope()) -> dict:
        rows = self.exceptions(scope)
        orders = [s for s in self.snapshot["shipments"].values() if s["order"]
                  and matches(s["order"]["carrier_code"], scope.carrier)
                  and matches(s["order"]["customer_tier"], scope.tier)]
        quality = [q for q in self.snapshot["quarantine"] if matches(q["carrier_code"], scope.carrier)]
        summary = allocation(rows)
        for field in ("carrier_code", "tier", "type"):
            summary["by_" + field] = {k: allocation(v) for k, v in groups(rows, field).items()}
        for kind in ("INCURRED_PENALTY", "DISPUTABLE_CHARGE", "POTENTIAL"):
            summary[kind.lower() + "_cents"] = sum(
                c["allocated_cents"] for c in rows if c["component_class"] == kind)
        return dict(summary, cutoff=self.revision["cutoff"], rule_version=self.revision["rule_version"],
                    open_count=sum(c["workflow_state"] != "RESOLVED" for c in rows),
                    identified_overcharge_cents=summary["disputable_charge_cents"],
                    verified_recovery_cents=None, sla=rate(orders),
                    sla_by_tier={t: rate([s for s in orders if s["order"]["customer_tier"] == t])
                                 for t in ("Enterprise", "Standard")},
                    stalled_count=sum(c["type"] == "STALLED_SHIPMENT" for c in rows),
                    quarantine_open_count=sum(not q["file"] for q in quality),
                    failed_files=sum(q["file"] for q in quality), visible_orders=len(orders),
                    orders_with_tracking=sum(bool(s["tracking"]) for s in orders),
                    orders_with_freight=sum(any(i["charge_type"] == "Freight" for i in s["invoices"])
                                            for s in orders))

    def shipment(self, order_id: str) -> dict | None:
        return self.snapshot["shipments"].get(order_id)

    def evidence(self, exception_id: str) -> dict:
        case = self.cases[exception_id]
        group = self.shipment(case["order_id"])
        missing = [k for k in ("order", "tracking", "invoices") if not group[k]]
        raw = [dict(self.db.execute("SELECT * FROM raw_records WHERE raw_id=?", (rid,)).fetchone())
               for rid in case["evidence"]]
        return dict(case=case, **group, raw=raw, missing=missing)

    def top_cases(self, scope: Scope = Scope()) -> list:
        return [self.evidence(c["exception_id"]) for c in self.exceptions(scope)[:3]]
