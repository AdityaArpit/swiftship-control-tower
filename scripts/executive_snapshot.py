"""Generate a factual reference export from the committed synthetic demo only."""

import json
from decimal import Decimal

from src.analytics import Analytics
from src.config import ROOT, load_rules
from src.db import connection, initialize
from src.reconciliation.engine import reconcile
from src.seed import seed


def usd(cents: int | None) -> str:
    return "Unknown" if cents is None else f"${Decimal(cents) / 100:,.2f}"


def diagnosis(bundle: dict) -> str:
    case, order, state = bundle["case"], bundle["order"], bundle["state"]
    calc = case["calculation"]
    lines = [f"{case['exception_id']} · {case['facts']['reason']} · {usd(case['allocated_cents'])} allocated."]
    if order:
        lines.append(f"{order['order_id']} ({order['customer_tier']}) promised {order['promised_at']}. "
                     f"Verified delivery {state['actual_delivery'] or 'unavailable'}. "
                     f"Contract {usd(order['contracted_rate_cents'])}.")
    if state["latest"]:
        event = state["latest"]
        lines.append(f"Latest credible scan {event['event_id']} {event['status']} at {event['occurred_at']}.")
    for bill in bundle["invoices"]:
        lines.append(f"{bill['invoice_id']} {bill['charge_type']} {usd(bill['amount_cents'])} "
                     f"issued {bill['issued_at']}.")
    if "tier_rate" in calc:
        lines.append(f"{usd(calc['order_value_cents'])} × {Decimal(calc['tier_rate']):.0%} "
                     f"= {usd(case['amount_cents'])} under the demo contract.")
    elif case["subtype"] == "DUPLICATE_CHARGE":
        lines.append(f"The one-bill rule assigns the entire {usd(calc['amount_cents'])} second charge "
                     "to this case without adding a second rate difference.")
    else:
        lines.append(f"Calculation uses {calc['formula']}.")
    lines.append(case["suggested_action"])
    return " ".join(lines)


def export(service: Analytics) -> dict:
    revision = service.revision.copy()
    revision["batches"] = json.loads(revision.pop("batches_json"))
    top = service.top_cases()
    return dict(basis="Synthetic gross exposure. Actual losses, verified recovery and savings are unmeasured.",
                revision=revision, records=service.snapshot["counts"], summary=service.summary(),
                actions=service.top_actions(), cases=[dict(diagnosis=diagnosis(t), evidence=t) for t in top])


def markdown(report: dict) -> str:
    rev, s = report["revision"], report["summary"]
    lines = ["# SwiftShip synthetic reconciliation", "", report["basis"], "",
             f"Cutoff {rev['cutoff']} · Rules {rev['rule_version']} · Revision {rev['revision']}", "",
             "Visible records — " + ", ".join(f"{v} {k}" for k, v in report["records"].items()), "",
             f"**{usd(s['total_risk_cents'])} quantified** across {s['exception_count']} cases. "
             f"{s['unknown_count']} cases have unknown impact. {s['quarantine_open_count']} open row errors.",
             "", f"Disputable {usd(s['disputable_charge_cents'])} · Incurred under demo rules "
             f"{usd(s['incurred_penalty_cents'])} · Potential {usd(s['potential_cents'])}", "",
             "## SLA eligibility", ""]
    for label, rate in {"Overall": s["sla"], **s["sla_by_tier"]}.items():
        pct = rate["percent"] + "%" if rate["percent"] else "N/A"
        lines.append(f"- {label} — {rate['numerator']}/{rate['denominator']} ({pct})")
    for label, key in [("Category", "by_type"), ("Carrier", "by_carrier_code"), ("Tier", "by_tier")]:
        lines.extend(["", f"## {label}", "", "| Group | Cases | Allocated | Unknown |", "|---|---:|---:|---:|"])
        for name, row in sorted(s[key].items()):
            lines.append(f"| {name} | {row['exception_count']} | {usd(row['total_risk_cents'])} | {row['unknown_count']} |")
    lines.extend(["", "## Highest-value actions", ""])
    for action in report["actions"]:
        lines.append(f"- {action['title']} · {action['owner']} · {usd(action['total_risk_cents'])} · "
                     f"{action['exception_count']} cases. {action['next_step']}")
    lines.extend(["", "## Highest allocated cases", ""])
    for case in report["cases"]:
        lines.extend([case["diagnosis"], ""])
    return "\n".join(lines)


def main() -> None:
    rules = load_rules()
    with connection(":memory:") as db:
        initialize(db, rules)
        seed(db, rules)
        reconcile(db, rules)
        report = export(Analytics(db))
    for ext, content in [("json", json.dumps(report, indent=2, ensure_ascii=False) + "\n"),
                         ("md", markdown(report))]:
        (ROOT / f"docs/executive_snapshot.{ext}").write_text(content, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
