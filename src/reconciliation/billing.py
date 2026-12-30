"""One attribution per invoice, in issue time and stable invoice ID order."""

from src.config import Rules


def difference_cents(bill: dict, order: dict | None) -> int | None:
    return bill["amount_cents"] - order["contracted_rate_cents"] if order else None


def findings(group: dict, rules: Rules):
    order, primary = group["order"], None
    for bill in group["invoices"]:
        freight = bill["charge_type"] == "Freight"
        amount = bill["amount_cents"]
        rate = order["contracted_rate_cents"] if order else None
        difference = difference_cents(bill,order)
        matches = ("carrier_code", "shipment_id", "service")
        mismatch = [k for k in matches if order and order[k] != bill[k]]
        if not order or mismatch:
            subtype = "MISMATCH" if order else "ORPHAN_BILL"
            reason = "ERP mismatch on " + ", ".join(mismatch) if order else "No corresponding ERP order"
            kind = "POTENTIAL" if freight else "UNKNOWN"
            exposure = amount if freight else None
        elif not freight:
            continue
        elif order["order_status"] == "Cancelled":
            subtype, reason = "CANCELLED_BILL", "Freight billed for a cancelled order"
            exposure, kind = amount, "DISPUTABLE_CHARGE"
        elif primary:
            subtype, reason = "DUPLICATE_CHARGE", f"Additional freight bill after {primary}"
            exposure, kind = amount, "DISPUTABLE_CHARGE"
        else:
            primary = bill["invoice_id"]
            if difference <= rules.invoice_tolerance_cents:
                continue
            subtype, reason = "ABOVE_RATE", "Freight exceeds the contracted rate beyond tolerance"
            exposure, kind = difference, "DISPUTABLE_CHARGE"
        formula = ("amount_cents − contracted_rate_cents" if subtype == "ABOVE_RATE" else
                   "full invoice amount_cents" if freight else "No attributable freight amount")
        calc = dict(formula=formula, invoice_id=bill["invoice_id"], primary_invoice=primary,
                    amount_cents=amount, currency=bill["currency"], original_amount=bill["original_amount"],
                    fx=bill["fx"], contracted_rate_cents=rate, difference_cents=difference,
                    tolerance_cents=rules.invoice_tolerance_cents, issued_at=bill["issued_at"])
        yield bill, subtype, reason, kind, exposure, calc
