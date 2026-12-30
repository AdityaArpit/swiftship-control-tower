from decimal import Decimal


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
