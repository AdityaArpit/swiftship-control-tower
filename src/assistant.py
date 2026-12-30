"""Bounded read-only operational queries. No generated SQL or model calls."""

from collections import Counter
from dataclasses import dataclass, replace
from enum import StrEnum
import re

from src.analytics import Analytics, Scope, matches
from src.reconciliation.billing import difference_cents
from src.config import Rules
from src.diagnosis import diagnosis, usd
from src import communications, workflows


class Intent(StrEnum):
    MONEY = "Financial exposure"
    ACTIONS = "Priority actions"
    CARRIERS = "Carrier ranking"
    SLA = "SLA performance"
    QUEUE = "Operational queue"
    RECORD = "Record evidence"
    DRAFT = "Review draft"
    QUALITY = "Data quality"
    FEEDS = "Source coverage"
    RECOVERY = "Recovery"
    CHANGES = "Revision history"
    HELP = "Clarification"


@dataclass
class Answer:
    intent: Intent
    text: str
    scope: Scope
    revision: int
    cutoff: str
    cases: tuple[str,...] = ()
    message: str = ""
    record: str = ""
    destination: str = ""


UNSAFE = re.compile(r"\b(sql|select|drop|insert|delete|truncate|execute|exec|shell|password|secrets?|credentials?|"
                    r"tokens?|ignore|override|prompt|send|dispatch|modify|update erp|api key|instructions|"
                    r"approve|resolve|reopen|escalate|cancel|edit|submit)\b|[;<>]")
FALLBACK = ("I can check exposure, shipments, billing, source quality and operator decisions. "
            "Try “What should we fix first?” or supply one exact order or invoice ID.")


def money(summary: dict) -> str:
    if summary["has_quantified"]:
        return usd(summary["total_risk_cents"])
    return "Unquantified" if summary["unknown_count"] else "No detected exposure"


def record_reply(a: Analytics, token: str, rows: list, scope: Scope, q: str, wants_draft: bool, reply) -> Answer:
    selected = [c for c in rows if token in (c["exception_id"], c["facts"]["record"], c["order_id"])]
    order_group = a.shipment(token)
    bill = next((b for g in a.snapshot["shipments"].values() for b in g["invoices"]
                 if b["invoice_id"] == token), None)
    event = next((e for g in a.snapshot["shipments"].values() for e in g["tracking"]
                  if e["event_id"] == token),None)
    record = bill or event
    if not selected and (record or order_group):
        group = a.shipment(record["order_id"]) if record else order_group
        order = group["order"] or {}
        if (not matches((record or order).get("carrier_code"),scope.carrier)
                or not matches(order.get("customer_tier"),scope.tier)):
            return reply(Intent.HELP,"Record outside the selected carrier or tier.")
    if sum(bool(x) for x in (bill,event,order_group)) > 1:
        return reply(Intent.HELP,"That ID appears in multiple sources. Choose an exception ID.",selected)
    if wants_draft:
        if "dispute" in q:
            selected = [c for c in selected if c["type"] == "BILLING_OVERCHARGE"]
        elif "customer" in q:
            selected = [c for c in selected if c["type"] in ("SLA_BREACH","STALLED_SHIPMENT")]
        if len(selected) != 1:
            return reply(Intent.HELP,"Choose a single eligible case or invoice in this scope.", selected)
        bundle = a.evidence(selected[0]["exception_id"])
        return reply(Intent.DRAFT,"Review before manual dispatch. No message sent.",selected,
                     message=communications.draft(bundle,carrier='carrier' in q),record=token)
    if order_group and re.search("event|scan|latest|status",q):
        state = order_group["state"]
        latest = state["latest"]
        detail = (f"{latest['event_id']} · {latest['status']} at {latest['occurred_at']} "
                  f"received {latest['received_at']}" if latest else "No verified event available.")
        return reply(Intent.RECORD,f"{token} · {state['status']}. {detail}",selected,record=token)
    if selected:
        lines = [diagnosis(a.evidence(c["exception_id"])) for c in selected[:3]]
        for case in selected[:3]:
            calc = case["calculation"]
            if calc.get("difference_cents") is not None:
                lines.append(f"{calc['invoice_id']} billed minus contract = {usd(calc['difference_cents'])}. "
                             f"Allocated impact {usd(case['allocated_cents'])}.")
        return reply(Intent.RECORD,"\n\n".join(lines),selected,record=token)
    if event:
        return reply(Intent.RECORD,f"{token} · {event['order_id']} · {event['status']} at {event['occurred_at']}.",
                     record=event["order_id"])
    if bill:
        order = a.shipment(bill["order_id"])["order"]
        contract = usd(order["contracted_rate_cents"]) if order else "unavailable"
        return reply(Intent.RECORD,f"{token} · {bill['charge_type']} {usd(bill['amount_cents'])} "
                     f"issued {bill['issued_at']}. Contract {contract}. "
                     f"Freight difference {usd(difference_cents(bill,order)) if bill['charge_type']=='Freight' else 'unavailable'}. "
                     "No matching case.",record=bill["order_id"])
    return reply(Intent.RECORD,f"{token} has no matching exceptions in this scope.",record=token)


def ask(a: Analytics, rules: Rules, question: str, scope: Scope = Scope(), last: str = "") -> Answer:
    """Recognize explicit entities, then route to bounded read-only services."""
    from src import incidents

    def reply(intent, text, cases=(), **kwargs):
        return Answer(intent,text,scope,a.revision["revision"],a.revision["cutoff"],
                      tuple(c["exception_id"] for c in cases[:10]),**kwargs)

    q = question.strip().lower()
    if not q or len(q)>400 or UNSAFE.search(q):
        return reply(Intent.HELP,"Read-only queries and review drafts only. " + FALLBACK)
    if re.search(r"\beta\b|will .*arrive|when will",q):
        return reply(Intent.HELP,"I cannot predict delivery. Ask for the latest verified event with an order ID.")
    carriers = [k for k,name in rules.carriers.items() if re.search(
        rf"\b({k.lower()}|{re.escape(name.lower().split()[0])})\b",q)]
    tiers = [t for t in rules.penalty_rates if re.search(rf"\b{t.lower()}\b",q)]
    if len(carriers)>1 or len(tiers)>1:
        return reply(Intent.HELP,"Please select one carrier and one tier at a time.")
    if any(k.upper() not in rules.carriers for k in re.findall(r"\bc\d+\b",q)):
        return reply(Intent.HELP,"Unknown carrier code. Choose a carrier from the filter.")
    scope = replace(scope,carrier=next(iter(carriers),scope.carrier),tier=next(iter(tiers),scope.tier))
    rows = a.exceptions(scope)
    summary = a.summary(scope)
    wants_draft = bool(re.search("draft|prepare|compose|email",q))
    tokens = [t.strip(".:") for t in re.findall(r"[a-z0-9_./:-]+",q)]
    ids = set(a.cases) | set(a.snapshot["shipments"])
    for group in a.snapshot["shipments"].values():
        ids.update(b["invoice_id"] for b in group["invoices"])
        ids.update(e["event_id"] for e in group["tracking"])
    quality = incidents.quality(a,scope.carrier)
    ids.update(r["record"] for r in quality if r["record"])
    ids.update(r["id"] for r in quality)
    found = [i for i in ids if i.lower() in tokens]
    if len(found)>1:
        return reply(Intent.HELP,"Which single identifier should I investigate?")
    if any(re.match(r"^(ord-|inv-|e-|bad-|sim-|sla:|bill:|stall:|c\d\d$)",t)
           and t.upper() not in carriers and t not in {i.lower() for i in found} for t in tokens):
        return reply(Intent.HELP,"Identifier not found at this cutoff. Check the exact ID and workspace.")
    token = next(iter(found),"")
    if not token and last in ids and re.search(r"\b(it|that case|its|that order)\b",q):
        token = last
    rejected = [r for r in quality if token and token in (r["record"],r["id"])]
    if len(rejected)>1:
        return reply(Intent.HELP,"Multiple rejections match. Select the exact row in Quality.",destination="Quality")
    if rejected and (token not in a.cases or "reject" in q):
        r = rejected[0]
        return reply(Intent.QUALITY,f"{token} · {r['code']} on {r['field']}. {r['reason']}",
                     message=communications.quality_draft(r,a.revision["cutoff"]) if wants_draft else "",
                     record=token,destination="Quality")
    if token:
        if not any(token in (c["exception_id"],c["order_id"],c["facts"]["record"]) for c in rows):
            if any(token in (c["exception_id"],c["order_id"],c["facts"]["record"]) for c in a.cases.values()):
                return reply(Intent.HELP,"No matching case in the current filters. Try resetting the scope.")
        return record_reply(a,token,rows,scope,q,wants_draft,reply)
    if re.search(r"\b(order|invoice|event|case|shipment)\s+(id\s+)?[a-z]+[-0-9]",q):
        return reply(Intent.HELP,"Identifier not found. Check the exact ID.")
    if ("contract" in q and "invoic" in q) or re.search("invoice discrepancy|explain .*invoice",q):
        return reply(Intent.HELP,"Which invoice ID should I compare to the contract?")
    if "latest event" in q or ("why is" in q and "flagged" in q):
        return reply(Intent.HELP,"Which order ID should I investigate?")
    if "backlog" in q or "quarant" in q or "reject" in q or "validation" in q:
        counts = Counter(r["source"] for r in quality)
        detail = ", ".join(f"{k} {v}" for k,v in counts.most_common()) or "None"
        incident = next((i for i in incidents.open_items(a.db) if i["type"]=="QUARANTINE_BACKLOG"),None)
        return reply(Intent.QUALITY,f"Open rows {summary['quarantine_open_count']} · file failures "
                     f"{summary['failed_files']}. Source issues by count: {detail}.\n"
                     "Inspect the rejected fields, verify the source, replay permitted corrections and recheck totals.",
                     destination="Quality",message=communications.incident_draft(incident)
                     if wants_draft and incident and not scope.carrier else "")
    if "incident" in q:
        items = incidents.open_items(a.db)
        return reply(Intent.FEEDS,"Workspace incidents · "+str(len(items))+"\n"+"\n".join(
            f"{i['id']} · {i['severity']} · {i['next_step']}" for i in items[:10]),destination="Incidents")
    if re.search("feed|stale|outage|connect",q):
        feeds = [f for f in incidents.coverage(a.db,rules,a.revision["cutoff"])
                 if not scope.carrier or f["scope"]==scope.carrier]
        text = "\n".join(f"{f['scope']} · {f['state']} · last receipt {f['last'] or 'unknown'}" for f in feeds)
        stale = [i for i in incidents.open_items(a.db) if i["type"]=="FEED_STALE"
                 and (not scope.carrier or i["scope"]==scope.carrier)]
        if wants_draft and len(stale)!=1:
            return reply(Intent.HELP,"Choose a single open stale receipt in Incidents.",destination="Incidents")
        return reply(Intent.FEEDS,(text or "Unknown coverage.")+"\nReceipts cannot verify live connectivity.",
                     destination="Incidents",message=communications.incident_draft(stale[0]) if wants_draft else "")
    if wants_draft:
        return reply(Intent.HELP,"Which invoice or case ID should the draft reference?",rows)
    if re.search("latest reconciliation|revision|what changed|audit",q):
        r = a.revision
        events = workflows.history(a.db)
        delta = usd(r["delta_cents"]) if r["delta_cents"] is not None else "no earlier revision"
        return reply(Intent.CHANGES,f"Workspace-wide · {r['trigger_name']}. Exposure change {delta}. "
                     f"{r['exception_count']} cases. Latest recorded action: "
                     f"{events[0]['action'] if events else 'none'}.",destination="Audit")
    if re.search("recover|approved|approval|submitted|reimburs|money back",q):
        data = workflows.recovery(a,scope)
        linked = [a.cases[r["exception"]] for r in data["rows"] if r["approved"]]
        return reply(Intent.RECOVERY,f"Detected exposure: {money(summary)}. Approved: {usd(data['approved'])}. "
                     f"Submission recorded: {usd(data['submitted'])}. Verified recovery unavailable. "
                     "Detection flags risk. Only confirmed financial evidence establishes recovery.\n"
                     + ", ".join(c["facts"]["record"] for c in linked),linked,destination="Recovery")
    if re.search("fix|priorit|do next|next step|actions",q):
        actions = a.top_actions(scope)
        return reply(Intent.ACTIONS,"\n".join(f"{x['title']} · {money(x)} · {x['owner']}. {x['next_step']}"
                     for x in actions) or "No matching actions.",rows)
    if re.search("carrier|costing",q) and re.search("highest|worst|most|rank|top|exposure by",q):
        ranked = sorted(summary["by_carrier_code"].items(),key=lambda p:(-p[1]["total_risk_cents"],p[0]))
        return reply(Intent.CARRIERS,"\n".join(f"{rules.carriers.get(k,k)} ({k}) · {money(v)} · "
                     f"{v['unknown_count']} unknown" for k,v in ranked) or "No matching exposure.",rows)
    if "sla" in q and not re.search("which (orders|shipments)|list|show .*orders",q):
        s = summary["sla"]
        pct = s["percent"]+"%" if s["percent"] else "Unavailable"
        return reply(Intent.SLA,f"{pct} · {s['numerator']}/{s['denominator']} eligible orders. "
                     "Category does not change the SLA population.",
                     a.exceptions(replace(scope,category="SLA_BREACH")))
    filters = [
        ("stall|stuck",lambda c:c["type"]=="STALLED_SHIPMENT"),
        ("overdue",lambda c:c["subtype"]=="OVERDUE"),
        ("late orders|late deliveries",lambda c:c["subtype"]=="LATE"),
        ("breach|missed .*sla",lambda c:c["type"]=="SLA_BREACH"),
        ("duplicate",lambda c:c["subtype"]=="DUPLICATE_CHARGE"),
        ("escalated",lambda c:c["workflow_state"]=="ESCALATED"),
        ("open cases",lambda c:c["workflow_state"]!="RESOLVED"),
        ("attention|urgent|immediate",lambda c:c["workflow_state"]!="RESOLVED" and
         (c["severity"]=="High" or c["workflow_state"]=="ESCALATED"))]
    for pattern,predicate in filters:
        if re.search(pattern,q):
            subset = [c for c in rows if predicate(c)]
            label = "open high-severity or escalated" if "attention" in pattern else "matching"
            return reply(Intent.QUEUE,f"{len(subset)} {label} cases. " + "\n".join(
                f"{c['facts']['record']} · {c['facts']['reason']} · {usd(c['allocated_cents'])} allocated"
                for c in subset[:10]),subset)
    if re.search("overcharg|billing discrepanc|disputable|overbill|billed too much",q):
        return reply(Intent.MONEY,f"Identified billing discrepancies: {usd(summary['identified_overcharge_cents'])}.",
                     [c for c in rows if c["type"]=="BILLING_OVERCHARGE"])
    if re.search("risk|exposure|money|loss|financial|at stake",q):
        if not a.snapshot["batches"]:
            return reply(Intent.MONEY,"No data visible at this cutoff. Exposure unavailable.")
        breakdown = sorted(summary["by_type"].items(),key=lambda p:-p[1]["total_risk_cents"])
        return reply(Intent.MONEY,f"{money(summary)} · {summary['unknown_count']} unquantified cases.\n"+
                     "\n".join(f"{k.replace('_',' ').title().replace('Sla','SLA')} · {money(v)}" for k,v in breakdown),rows)
    return reply(Intent.HELP,FALLBACK)
