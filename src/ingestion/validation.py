"""Pure source contracts shared by preview, import and future correction."""

import re
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP, localcontext

from src.config import Rules

# table, natural key, mandatory source fields
SOURCES = {
    "orders": ("orders", "order_id", "order_id customer_id customer_name customer_tier carrier_code "
               "shipment_id order_value currency contracted_rate created_at promised_at order_status"),
    "tracking": ("tracking_events", "event_id", "event_id order_id carrier_code status occurred_at"),
    "invoices": ("invoices", "invoice_id", "invoice_id order_id shipment_id carrier_code charge_type "
                 "amount currency issued_at billing_status"),
}
OPTIONAL = {"orders": "rate_currency cancelled_at service", "tracking": "received_at location message",
            "invoices": "claim_reference service"}
ALIASES = {"orderId": "order_id", "eventId": "event_id", "invoiceId": "invoice_id",
           "promised_delivery": "promised_at", "promised_delivery_date": "promised_at",
           "currency_code": "currency", "carrierCode": "carrier_code"}


class Invalid(ValueError):
    def __init__(self, code: str, field: str, reason: str):
        self.code, self.field = code, field
        super().__init__(f"{field}: {reason}")


def describe(source: str) -> dict:
    required = SOURCES[source][2].split()
    optional = OPTIONAL[source].split()
    return {"required": required, "optional": optional,
            "aliases": {k: v for k, v in ALIASES.items() if v in required + optional}}


def fields(source: str, row: dict) -> dict:
    spec = describe(source)
    result = {}
    for key, value in row.items():
        name = spec["aliases"].get(key, key)
        if name not in spec["required"] + spec["optional"]:
            continue
        if value is not None and not isinstance(value, (str, Decimal)):
            raise Invalid("INVALID_FIELD", name, "expected a scalar string or decimal")
        text = "" if value is None else str(value).strip()
        if name in result and result[name] != text:
            raise Invalid("SCHEMA_MISMATCH", name, "conflicting aliases")
        result[name] = text
    for name in spec["required"]:
        if not result.get(name):
            raise Invalid("MISSING_FIELD", name, "required value missing")
    return result


def utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def timestamp(field: str, value: str, rules: Rules) -> str:
    try:
        if re.fullmatch(r"\d{2}/\d{2}/\d{4}( \d{2}:\d{2}:\d{2})?", value):
            fmt = "%d/%m/%Y" + (" %H:%M:%S" if len(value) > 10 else "")
            dt = datetime.strptime(value, fmt)
        elif re.fullmatch(r"\d{4}-\d\d-\d\d([T ]\d\d:\d\d(:\d\d(\.\d{1,6})?)?(Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?)?", value):
            dt = datetime.fromisoformat(value)
        else:
            raise ValueError
        if len(value) == 10:
            if field in ("occurred_at", "received_at"):
                raise ValueError
            if field == "promised_at":
                dt = datetime.combine(dt.date(), rules.promise_day_end)
        return utc(dt)
    except (ValueError, OverflowError):
        code = "AMBIGUOUS_DATE" if re.fullmatch(r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}", value) else "INVALID_DATE"
        raise Invalid(code, field, f"invalid date or precision {value[:80]!r}") from None


def money(field: str, value: str, currency: str, rules: Rules) -> tuple[int, str]:
    if currency not in rules.fx_usd:
        raise Invalid("UNSUPPORTED_CURRENCY", "rate_currency" if field == "contracted_rate" else "currency",
                      f"unknown currency {currency[:20]!r}")
    match = re.fullmatch(r"(?:(USD|EUR|GBP|INR|€|£)\s*)?([0-9]{1,16}(?:\.[0-9]{1,12})?)", value.upper())
    if match:
        prefix, number = match.groups()
        if not prefix or {"€": "EUR", "£": "GBP"}.get(prefix, prefix) == currency:
            fx = rules.fx_usd[currency]
            with localcontext() as ctx:
                ctx.prec = 40 + len(fx.as_tuple().digits)
                cents = (Decimal(number) * fx * 100).to_integral_value(rounding=ROUND_HALF_UP)
                if cents <= 2**63 - 1:
                    return int(cents), str(fx)
    raise Invalid("INVALID_AMOUNT", field, f"invalid or inconsistent {currency} amount {value[:60]!r}")


def normalize(source: str, row: dict, received: str, rules: Rules) -> dict:
    """Return database-ready values without consulting or changing workspace state."""
    f = fields(source, row)

    def choose(key, choices, code="UNKNOWN_STATUS"):
        for option in choices:
            if f[key].casefold() == option.casefold():
                return option
        raise Invalid(code, key, f"unsupported value {f[key][:60]!r}")

    data = {"carrier_code": choose("carrier_code", rules.carriers, "UNKNOWN_CARRIER")}
    for key in SOURCES[source][2].split():
        if key.endswith("_id"):
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", f[key]):
                raise Invalid("INVALID_ID", key, "expected a stable identifier")
            data[key] = f[key]
        if key.endswith("_at"):
            data[key] = timestamp(key, f[key], rules)
    if source == "tracking":
        return dict(data, status=choose("status", ["PickedUp", "InTransit", "Delayed", "OutForDelivery", "Delivered"]),
                    received_at=timestamp("received_at", f["received_at"], rules) if f.get("received_at") else received,
                    location=f.get("location") or None, message=f.get("message") or None)

    currency = f["currency"].upper()
    data.update(service=choose("service", [rules.default_service]) if f.get("service") else rules.default_service,
                rule_version=rules.version)
    if source == "invoices":
        cents, fx = money("amount", f["amount"], currency, rules)
        kind = choose("charge_type", ["Freight", "Credit", "RefundClaim"])
        status = choose("billing_status", {"Freight": ["Issued", "Paid"], "Credit": ["Credit"],
                                           "RefundClaim": ["Claim"]}[kind])
        return dict(data, charge_type=kind, original_amount=f["amount"], currency=currency, fx=fx,
                    amount_cents=cents, billing_status=status, claim_reference=f.get("claim_reference") or None)

    status = choose("order_status", ["Active", "Cancelled"])
    if status == "Cancelled" and not f.get("cancelled_at"):
        raise Invalid("MISSING_FIELD", "cancelled_at", "required for cancellation")
    rate_currency = (f.get("rate_currency") or currency).upper()
    value, value_fx = money("order_value", f["order_value"], currency, rules)
    rate, rate_fx = money("contracted_rate", f["contracted_rate"], rate_currency, rules)
    return dict(data, customer_name=f["customer_name"], customer_tier=choose("customer_tier", rules.penalty_rates),
                order_status=status, cancelled_at=timestamp("cancelled_at", f["cancelled_at"], rules)
                if f.get("cancelled_at") else None, original_value=f["order_value"], value_currency=currency,
                value_fx=value_fx, order_value_cents=value, original_rate=f["contracted_rate"],
                rate_currency=rate_currency, rate_fx=rate_fx, contracted_rate_cents=rate)
