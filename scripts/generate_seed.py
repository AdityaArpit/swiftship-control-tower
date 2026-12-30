"""Generate synthetic inputs only. Expected cases are separately maintained."""

import csv
import json
import random
from pathlib import Path

from src.config import ROOT, load_rules


def generate(directory: Path = ROOT / "data") -> None:
    rng = random.Random(load_rules().seed)
    orders, events, invoices = [], [], []
    for i in range(1, 81):
        oid, shipment = f"ORD-{i:03}", f"S-{i:03}"
        carrier = f"C0{1 + (i-1) % 4}"
        currency = ["USD", "EUR", "GBP", "INR"][rng.randrange(4)] if i > 20 else "USD"
        cancelled = i == 10
        promise = "2027-01-02" if i in (5, 6, 7, 8) else "20/12/2026 12:00:00"
        orders.append(dict(order_id=oid, customer_id=f"AC-{i}", customer_name=f"Demo Partner {i}",
                           customer_tier="Standard" if i % 2 else "Enterprise", carrier_code=carrier,
                           shipment_id=shipment, order_value="2000" if i <= 20 else str(rng.randint(500, 8000)),
                           currency=currency, contracted_rate="100", created_at="2026-12-01",
                           promised_delivery_date=promise, order_status="Cancelled" if cancelled else "Active",
                           cancelled_at="2026-12-03" if cancelled else ""))
        last = {4: "2026-12-22T10:00:00Z", 5: "2026-12-30T12:00:00Z",
                6: "2026-12-29T00:00:00Z", 7: "2026-12-28T23:59:59Z", 8: "2026-12-24T10:00:00Z"}
        delivery = {2: "2026-12-21T15:00:00+02:00", 3: "2026-12-22T10:00:00Z",
                    11: "2026-12-20T12:00:00Z"}.get(i, "2026-12-19T12:00:00Z")
        steps = [("PickedUp", "2026-12-05 08:00:00"), ("InTransit", "2026-12-10T08:00:00Z"),
                 ("OutForDelivery", "2026-12-18T12:00:00Z"), ("Delivered", delivery)]
        if i in last:
            steps = steps[:2] + [("Delayed", last[i])]
        if i == 9:
            steps.append(("InTransit", "2026-12-20T08:00:00Z"))
        for j, (status, occurred) in enumerate([] if cancelled else steps, 1):
            events.append(dict(event_id=f"E-{i:03}-{j}", order_id=oid, carrier_code=carrier,
                               status=status, occurred_at=occurred,
                               received_at="2026-12-25T00:00:00Z" if i == 1 and j == 2 else occurred))
        amount = {10: "80", 12: "USD 150.00", 13: "101", 14: "101.01", 15: "€100.00"}.get(i, "100")
        invoices.append(dict(invoice_id=f"INV-{i:03}", order_id=oid, shipment_id=shipment, carrier_code=carrier,
                             amount=amount, currency="eur" if i == 15 else currency, charge_type="Freight",
                             issued_at="2026-12-26", billing_status="Issued"))

    def write(folder, order_rows, tracking_rows, invoice_rows):
        path = directory / folder
        path.mkdir(parents=True, exist_ok=True)
        for name, rows in [("orders", order_rows), ("invoices", invoice_rows)]:
            with (path / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        (path / "tracking.json").write_text(json.dumps(tracking_rows, indent=2) + "\n",
                                             encoding="utf-8", newline="\n")

    write("clean", orders[:1], events[:4], invoices[:1])
    orders.extend([orders[0], dict(orders[0], order_id="BAD-DATE", created_at="2026-02-30"),
                   dict(orders[1], order_id="BAD-CARRIER", carrier_code=""),
                   dict(orders[2], order_id="BAD-TIER", customer_tier="VIP")])
    first = events[0]
    events.append(dict(first, event_id="E-ORPHAN", order_id="ORD-X"))
    rng.shuffle(events)
    events.extend([first, dict(first, status="Delayed"), dict(first, event_id="BAD-TIME", occurred_at="yesterday"),
                   dict(first, event_id="BAD-ORDER", order_id="")])
    invoices += [dict(invoices[11], invoice_id="INV-DUP", issued_at="2026-12-27"),
                 dict(invoices[0], invoice_id="INV-ORPHAN", order_id="ORD-Y", shipment_id="S-Y", amount="60")]
    for i in range(21, 39):
        invoices.append(dict(invoices[i-1], invoice_id=f"CLAIM-{i}", amount=str(rng.randint(1, 45)),
                             charge_type="RefundClaim", billing_status="Claim"))
    invoices.extend([invoices[0], dict(invoices[0], invoice_id="BAD-FX", currency="XYZ"),
                     dict(invoices[0], invoice_id="BAD-AMOUNT", amount="$1,23")])
    write("raw", orders, events, invoices)


if __name__ == "__main__":
    generate()
