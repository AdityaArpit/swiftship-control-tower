"""Review-only correspondence. No message transport."""

from src.diagnosis import usd


def dispute(bundle: dict) -> tuple[str, str, str]:
    case, order = bundle["case"], bundle["order"]
    calc = case["calculation"]
    invoice = calc["invoice_id"]
    reason = case["facts"]["reason"]
    if case["subtype"] == "CANCELLED_BILL":
        reason += f" on an order cancelled at {order['cancelled_at']}"
    body = (
        f"Hello billing team,\n\nPlease review {invoice} for order {case['order_id']} "
        f"({order['shipment_id']}), issued {calc['issued_at']}. "
        f"The invoice is {usd(calc['amount_cents'])} in USD against contracted freight of "
        f"{usd(calc['contracted_rate_cents'])}. {reason}.\n\n"
        f"We dispute {usd(case['allocated_cents'])}. "
        "Please confirm the charge basis or provide a corrected invoice or credit reference.\n\n"
        "SwiftShip Finance")
    return "Carrier billing team · placeholder", f"Freight dispute · {invoice} / {case['order_id']}", body


def update(bundle: dict) -> tuple[str, str, str]:
    order, state = bundle["order"], bundle["state"]
    latest = state["latest"]
    if state["actual_delivery"]:
        detail = f"Delivery was recorded at {state['actual_delivery']}, after the promised deadline."
        action = "Please let us know if this delivery record is incorrect so we can investigate."
    else:
        detail = (f"The last recorded status was {latest['status']} at {latest['occurred_at']}."
                  if latest else "No tracking update was available.")
        if bundle["case"]["type"] == "STALLED_SHIPMENT":
            detail += " The last recorded scan is older than our tracking threshold."
        else:
            detail += " The promised time has passed."
        action = ("Delivery has not been confirmed. Our next step is to request confirmation from the carrier. "
                  "We have no verified arrival estimate yet.")
    return ("Customer · placeholder", f"Shipment update · {order['order_id']}",
            f"Hello,\n\nThe promised delivery time for order {order['order_id']} is "
            f"{order['promised_at']}. {detail}\n\n{action}\n\nSwiftShip Customer Care")


def correction(bundle: dict) -> tuple[str,str,str]:
    case = bundle["case"]
    facts = case["facts"]
    source = facts["record"]
    invoice = next((b for b in bundle["invoices"] if b["invoice_id"] == source),None)
    recipient = "Finance and integration support" if invoice else "Data integration team"
    details = []
    if invoice:
        details.append(f"Invoice {source} issued {invoice['issued_at']} · {usd(invoice['amount_cents'])} USD "
                       f"after conversion · {invoice['carrier_code']} / {invoice['shipment_id']}.")
    if bundle["order"]:
        order = bundle["order"]
        details.append(f"ERP {order['order_id']} · {order['carrier_code']} / {order['shipment_id']}.")
        if order["cancelled_at"]:
            details.append("Cancelled at "+order["cancelled_at"]+".")
    else:
        details.append("Matching ERP evidence unavailable.")
    for e in bundle["tracking"]:
        if e["event_id"] == source or case["subtype"]=="STATUS_CONFLICT":
            details.append(f"{e['event_id']} · {e['carrier_code']} · {e['status']} at {e['occurred_at']}, "
                           f"received {e['received_at']}.")
    if case["subtype"] == "ID_CONFLICT":
        details.append("Compare accepted and conflicting evidence " + ", ".join(
            r["raw_id"] for r in bundle["raw"] if r["source_record_id"] == source) + ".")
    return (recipient+" · placeholder", f"Verify {source} / {case['order_id']}",
            f"{facts['reason']}. " + " ".join(details) +
            "\n\nPlease verify the canonical source record and return a corrected export. "
            "Hold any unsupported charge for review. No reimbursement is confirmed.")


def trace(bundle: dict) -> tuple[str,str,str]:
    order,state = bundle["order"],bundle["state"]
    event = state["latest"]
    detail = (f"{event['event_id']} · {event['status']} at {event['occurred_at']}"
              if event else "Unavailable")
    return ("Carrier operations · placeholder",f"Tracking review · {order['order_id']}",
            f"{bundle['case']['facts']['reason']}. Shipment {order['shipment_id']} was promised for "
            f"{order['promised_at']}. Latest scan: {detail}. Please confirm the shipment history "
            "and provide verified delivery evidence or a current status.")


TEMPLATES = {"BILLING_OVERCHARGE": dispute, "SLA_BREACH": update, "STALLED_SHIPMENT": update,
             "ORPHAN_CONFLICT": correction}


def draft(bundle: dict, *, carrier=False) -> str:
    case = bundle["case"]
    renderer = trace if carrier and case["type"] in ("SLA_BREACH","STALLED_SHIPMENT") else TEMPLATES[case["type"]]
    recipient, subject, body = renderer(bundle)
    return f"To: {recipient}\nSubject: {subject}\nAs of: {case['facts']['cutoff']}\n\n{body}"


def quality_draft(row: dict, cutoff: str) -> str:
    role = {"orders":"ERP support","tracking":"Carrier integration","invoices":"Finance integration"}[row["source"]]
    return (f"To: {role} · placeholder\nSubject: {row['code']} · {row['source']}\nAs of: {cutoff}\n\n"
            f"Batch {row['batch']} received {row['received']}. Record {row['record'] or 'unavailable'}, "
            f"row {row['row'] or 'file level'}. Field {row['field']}. {row['reason']}.\n\n"
            "Please check the source mapping, correct the rejected data and provide a validated re-export. "
            "Keep the original evidence for comparison.")


def incident_draft(item: dict) -> str:
    return (f"To: {item['owner']} · placeholder\nSubject: {item['type']} · {item['scope']}\n"
            f"As of: {item['cutoff']} · Synthetic workspace\n\n{item['detail']}\n\n{item['next_step']} "
            "Please confirm the outcome and reference the affected batch. This is a file-based assessment.")
