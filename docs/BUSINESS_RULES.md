# Synthetic contract assumptions

The executable settings live in [business_rules.yaml](../config/business_rules.yaml). Ingestion normalizes source money and reconciliation allocates exposure from stored cents.

- Report 1–30 December 2026 UTC as of midnight 31 December. Source timestamps default to UTC. Date-only promises end at 23:59:59. Separate demo receipt time from audit time.
- Multiply original decimal amounts by fixed USD factors of USD 1, EUR 1.10, GBP 1.25 and INR 0.012. Round once to cents using ROUND_HALF_UP. Preserve originals, FX and rule version.
- Late delivery or strictly overdue active order incurs one assumed penalty of 5% Enterprise or 2% Standard, rounded half up from normalized cents. Exclude cancellations and unresolved terminal ambiguity. Eligible orders are due or credibly delivered by cutoff. Empty denominator means N/A.
- Active shipment silence must exceed 48 hours. Missing tracking is a quality issue. Stalls share SLA:<order_id> with breaches. Breach takes priority over potential risk.
- Allocate FREIGHT:<invoice_id> once. Unsupported freight is potential pending verification. Matched cancelled charges are fully disputable. Otherwise sort by issue time and ID. Additional distinct bills count in full. On the primary bill only, excess strictly over 100 cents counts in full. A retransmission adds nothing.
- Sum active primary allocations only. Unknown amounts stay NULL and are counted separately. Claims, workflow approval and resolution do not establish recovery. Report observed credits separately. The scenario estimate is not a measured loss or savings target.
- Feed stale after more than 24 hours since successful receipt. Alert at five open quarantines or at least 10% quarantined in the latest non-repeat batch of at least ten rows. Imports are capped at 5,000 rows and 2 MiB.

## Analytical scope

- Carrier and tier narrow eligible shipments. Category filters affect cases and exposure only. Count unique eligible ERP orders. The seeded denominator excludes one cancellation, one contradictory delivery and four undelivered future promises.
- Quarantine counts use carrier evidence from the original row, regardless of tier and business category. Unknown carrier rows appear in All or Unknown. File failures are separate. Quality status reflects current unresolved rows among visible batches.
- Completeness counts visible ERP orders with any linked tracking or freight by order ID. These counts indicate presence, not agreement. Unsupported freight uses the billed carrier, with unknown tier when ERP is absent.
- The total sums primary cents only. A shared stall has zero additional allocation. Unknown cases carry NULL. If no amount is quantified, use the has_quantified flag to avoid claiming no risk. Display the unknown count alongside every total.
- Rank grouped actions by allocated cents then action key. For cases, sort descending by allocation, unknown last, then stable ID. The number of pending operational cases may exceed the number of financial components.
