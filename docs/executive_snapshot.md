# SwiftShip synthetic reconciliation

Synthetic gross exposure. Actual losses, verified recovery and savings are unmeasured.

Cutoff 2026-12-31T00:00:00.000000Z · Rules demo-v1 · Revision 1

Visible records — 100 invoices, 80 orders, 313 tracking

**$731.01 quantified** across 15 cases. 3 cases have unknown impact. 8 open row errors.

Disputable $291.01 · Incurred under demo rules $240.00 · Potential $200.00

## SLA eligibility

- Overall — 3/74 (4.05%)
- Enterprise — 2/37 (5.41%)
- Standard — 1/37 (2.70%)

## Category

| Group | Cases | Allocated | Unknown |
|---|---:|---:|---:|
| BILLING_OVERCHARGE | 5 | $291.01 | 0 |
| ORPHAN_CONFLICT | 4 | $60.00 | 3 |
| SLA_BREACH | 3 | $240.00 | 0 |
| STALLED_SHIPMENT | 3 | $140.00 | 0 |

## Carrier

| Group | Cases | Allocated | Unknown |
|---|---:|---:|---:|
| C01 | 4 | $60.00 | 3 |
| C02 | 3 | $181.01 | 0 |
| C03 | 3 | $90.00 | 0 |
| C04 | 5 | $400.00 | 0 |

## Tier

| Group | Cases | Allocated | Unknown |
|---|---:|---:|---:|
| Enterprise | 8 | $581.01 | 0 |
| Standard | 5 | $90.00 | 2 |
| Unknown | 2 | $60.00 | 1 |

## Highest-value actions

- Dispute freight charges · Finance · $291.01 · 5 cases. Verify the contract and request corrected invoices.
- Investigate SLA breaches · Operations · $240.00 · 3 cases. Review promised and actual times and escalate overdue orders.
- Trace stalled shipments · Operations · $140.00 · 3 cases. Request a current carrier scan and confirm shipment status.

## Highest allocated cases

BILL:INV-DUP:DUPLICATE_CHARGE · Additional freight bill after INV-012 · $150.00 allocated. ORD-012 (Enterprise) promised 2026-12-20T12:00:00.000000Z. Verified delivery 2026-12-19T12:00:00.000000Z. Contract $100.00. Latest credible scan E-012-4 Delivered at 2026-12-19T12:00:00.000000Z. INV-012 Freight $150.00 issued 2026-12-26T00:00:00.000000Z. INV-DUP Freight $150.00 issued 2026-12-27T00:00:00.000000Z. The one-bill rule assigns the entire $150.00 second charge to this case without adding a second rate difference. Verify the contract and request corrected invoices.

SLA:ORD-002 · Delivered after the promise · $100.00 allocated. ORD-002 (Enterprise) promised 2026-12-20T12:00:00.000000Z. Verified delivery 2026-12-21T13:00:00.000000Z. Contract $100.00. Latest credible scan E-002-4 Delivered at 2026-12-21T13:00:00.000000Z. INV-002 Freight $100.00 issued 2026-12-26T00:00:00.000000Z. $2,000.00 × 5% = $100.00 under the demo contract. Review promised and actual times and escalate overdue orders.

SLA:ORD-004 · Promise passed without verified delivery · $100.00 allocated. ORD-004 (Enterprise) promised 2026-12-20T12:00:00.000000Z. Verified delivery unavailable. Contract $100.00. Latest credible scan E-004-3 Delayed at 2026-12-22T10:00:00.000000Z. INV-004 Freight $100.00 issued 2026-12-26T00:00:00.000000Z. $2,000.00 × 5% = $100.00 under the demo contract. Review promised and actual times and escalate overdue orders.
