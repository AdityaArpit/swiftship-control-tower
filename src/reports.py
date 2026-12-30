"""Public report fields only. Amounts are integer USD cents, unknown amounts stay empty."""

import csv
from dataclasses import asdict, replace
from decimal import Decimal, ROUND_HALF_UP
from io import StringIO
import json

from src import incidents, workflows
from src.analytics import Analytics, Scope

POLICY = ("Cases and financials use all filters. SLA uses carrier and tier. Quality uses carrier only. "
          "Incidents and audit cover the workspace. Audit includes all recorded activity across cutoffs.")


def opportunity(summary: dict, billing: int, incurred: int, potential: int) -> int:
    """Model whole-percent reductions on unique allocated class totals, rounded once per class."""
    result = 0
    for field,percent in (("disputable_charge_cents",billing),("incurred_penalty_cents",incurred),
                          ("potential_cents",potential)):
        if type(percent) is not int or not 0 <= percent <= 100:
            raise ValueError("Choose a whole percentage from 0 to 100.")
        result += int((Decimal(summary[field])*percent/100).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
    return result


def spreadsheet(value):
    if isinstance(value,str) and value.lstrip().startswith(("=","+","-","@")):
        return "'" + value
    return value


def csv_data(fields, rows) -> str:
    out = StringIO(newline="")
    writer = csv.writer(out,quoting=csv.QUOTE_ALL)
    writer.writerow(fields)
    for row in rows:
        writer.writerow(spreadsheet(row.get(k)) for k in fields)
    return out.getvalue()


def snapshot(a: Analytics, scope: Scope, workspace: str) -> dict:
    state = workflows.recovery(a,scope)
    summary = state["summary"]
    names = set(summary["by_carrier_code"])
    names.update(g["order"]["carrier_code"] for g in a.snapshot["shipments"].values() if g["order"])
    carriers = []
    for name in sorted(names):
        if scope.carrier and scope.carrier != name:
            continue
        s = a.summary(replace(scope,carrier=name))
        if s["visible_orders"] or s["exception_count"]:
            carriers.append(dict(carrier=name,orders=s["visible_orders"],eligible=s["sla"]["denominator"],
                breaches=s["sla"]["numerator"],breach_percent=s["sla"]["percent"],
                cases=s["exception_count"],unknown=s["unknown_count"],allocated_cents=s["total_risk_cents"]))
    return dict(workspace=workspace,revision=a.revision["revision"],scope=asdict(scope),policy=POLICY,
                visible_batches=len(a.snapshot["batches"]),
                summary=summary,carriers=carriers,actions=a.top_actions(scope),incidents=incidents.open_items(a.db),
                recovery={k:state[k] for k in ("approved","submitted","escalated","resolved")},
                units="USD cents. Approval and submission overlap. Verified recovery unavailable.")


def exports(a: Analytics, report: dict) -> dict[str,str]:
    scope = Scope(**report["scope"])
    rows = [dict(c,record=c["facts"]["record"]) for c in a.exceptions(scope)]
    fields = "exception_id order_id record carrier_code tier type subtype severity workflow_state exposure_key component_class allocated_cents".split()
    audit = [{k:r[k] for k in ("event_time_utc","action","target_type","target_id")} for r in workflows.history(a.db)]
    return {
        "financial.csv":csv_data(fields,(r for r in rows if not r["shared"])),
        "exceptions.csv":csv_data(fields+["shared","primary_exception_id","amount_cents"],rows),
        "carriers.csv":csv_data("carrier orders eligible breaches breach_percent cases unknown allocated_cents".split(),
                                report["carriers"]),
        "quarantine.csv":csv_data("source batch received row record code field reason id".split(),
                                  incidents.quality(a,scope.carrier)),
        "audit.json":json.dumps(audit,indent=2),
        "executive.json":json.dumps(report,indent=2),
    }
