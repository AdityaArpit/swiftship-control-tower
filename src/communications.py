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
        action = ("Delivery has not been confirmed. Our next step is to request confirmation from the carrier. "
                  "We have no verified arrival estimate yet.")
    return ("Customer · placeholder", f"Shipment update · {order['order_id']}",
            f"Hello,\n\nThe promised delivery time for order {order['order_id']} is "
            f"{order['promised_at']}. {detail}\n\n{action}\n\nSwiftShip Customer Care")


TEMPLATES = {"BILLING_OVERCHARGE": dispute, "SLA_BREACH": update, "STALLED_SHIPMENT": update}


def draft(bundle: dict) -> str:
    case = bundle["case"]
    recipient, subject, body = TEMPLATES[case["type"]](bundle)
    return f"To: {recipient}\nSubject: {subject}\nAs of: {case['facts']['cutoff']}\n\n{body}"
