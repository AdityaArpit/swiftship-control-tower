"""Reconstruct credible delivery, eligibility and strictly timed shipping faults."""

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from src.config import Rules


def assess(group: dict, cutoff: str, rules: Rules) -> dict:
    order = group["order"]
    events = group["tracking"]
    valid = [e for e in events if order and e["carrier_code"] == order["carrier_code"]]
    delivered = next((e["occurred_at"] for e in valid if e["status"] == "Delivered"), None)
    cancelled = bool(order and order["order_status"] == "Cancelled")
    conflict = None
    if any(a["occurred_at"] == b["occurred_at"] and a["status"] != b["status"]
           for a, b in zip(valid, valid[1:])):
        conflict = "Conflicting statuses at the same occurrence time"
    elif delivered and cancelled:
        conflict = "Delivery and cancellation both recorded"
    elif delivered and any(e["occurred_at"] > delivered and e["status"] != "Delivered" for e in valid):
        conflict = "Nonterminal status occurred after delivery"
    uncertain = bool(conflict or any(c["terminal"] for c in group["collisions"]) or (order and any(
        e["status"] == "Delivered" and e["carrier_code"] != order["carrier_code"] for e in events)))
    if uncertain:
        delivered = None
    latest = valid[-1] if valid else None
    active = bool(order and not cancelled and not uncertain)
    eligible = bool(active and (delivered or order["promised_at"] <= cutoff))
    breach = eligible and (delivered or cutoff) > order["promised_at"]
    elapsed = datetime.fromisoformat(cutoff) - datetime.fromisoformat(latest["occurred_at"]) if latest else None
    stalled = bool(active and not delivered and latest and elapsed > timedelta(hours=rules.stall_hours))
    status = ("Uncertain" if uncertain else "Cancelled" if cancelled else
              latest["status"] if latest else "Missing")
    return dict(actual_delivery=delivered, status_conflict=conflict, status=status, eligible=eligible,
                breached=breach, stalled=stalled, latest=latest, missing_tracking=bool(active and not valid),
                elapsed=str(elapsed) if elapsed is not None else None,
                lateness=str(datetime.fromisoformat(delivered or cutoff) -
                             datetime.fromisoformat(order["promised_at"])) if breach else None)


def penalty(order: dict, rules: Rules) -> tuple[int, dict]:
    value = order["order_value_cents"]
    rate = rules.penalty_rates[order["customer_tier"]]
    cents = int((Decimal(value) * rate).to_integral_value(rounding=ROUND_HALF_UP))
    return cents, dict(formula="round_half_up(order_value_cents × tier_rate)", order_value_cents=value,
                       tier_rate=str(rate), fx=order["value_fx"],
                       original_value=order["original_value"], currency=order["value_currency"])
