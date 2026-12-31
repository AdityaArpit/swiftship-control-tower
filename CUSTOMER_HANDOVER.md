# SwiftShip Control Tower — Customer Handover

## Executive summary

SwiftShip Control Tower connects three sources that are usually managed separately:

- ERP order records
- Carrier tracking events
- Billing invoices and claims

The purpose of SwiftShip Control Tower is to spot delivery failures, billing mistakes and data-quality problems before they turn into hidden operational or financial losses.

SwiftShip Control Tower checks each file, cleans and normalizes the data, finds duplicate entries and puts invalid rows aside. It then matches orders, shipment events and invoices to produce exceptions, show financial impact and suggest actions.

The current workspace is built from synthetic data and should be treated as a controlled demonstration, not a real financial report.

## Current diagnosis and opportunity

The demo workspace found:

- Quantified exposure: **$731.01**
- Disputable billing: **$291.01**
- Assumed incurred SLA penalties: **$240.00**
- Potential exposure: **$200.00**
- Detected exceptions: **15**
- Unquantified risks: **3**
- Quarantined records: **8**
- SLA breaches: **3 of 74 eligible orders, or 4.05%**

These numbers show the exposure found and the operational opportunity to improve. They do not guarantee savings, confirm losses or prove recovery.

The highest-value action groups are:

1. **Dispute freight charges — $291.01**
2. **Investigate SLA breaches — $240.00**
3. **Trace stalled shipments — $140.00**

The first task for SwiftShip Control Tower is to check the billing differences with Finance and the carriers that sent the charges, while Operations looks into the SLA breaches and stalled shipments.

## Highest-priority diagnosis

The clearest single case is `INV-DUP`, linked to order `ORD-012` and carrier ExpressLink.

The evidence shows:

- Original invoice: `INV-012`
- Additional invoice: `INV-DUP`
- Contract freight amount: **$100.00**
- Additional duplicate freight charge: **$150.00**
- Shipment: `ORD-012`
- Carrier: ExpressLink

SwiftShip Control Tower ties the ERP order, carrier events and billing records so that the duplicate charge can be examined against the original shipment evidence.

The suggested action is to ask ExpressLink to confirm whether the extra invoice is correct. If it is a duplicate, the team should request a corrected invoice or credit note. SwiftShip Control Tower creates a review-ready carrier dispute email but does not send it automatically.

Other key cases are `ORD-002` and `ORD-004`, both tied to Enterprise SLA performance.

## Day 1 dependencies

Before using SwiftShip Control Tower with production data, the following items must be checked:

- ERP order export or API access
- Carrier tracking feed or API access
- Billing ledger export
- Stable order, shipment and invoice identifiers
- Carrier-code mapping
- Contract freight-rate definitions
- Customer-tier SLA policies
- Currency and timezone rules
- Owner for Finance exceptions
- Owner for Operations exceptions
- Owner for data and integration incidents
- Approved reporting cutoff and reconciliation schedule
- Secure deployment and access-control policy

The financial and operational rules must be approved before SwiftShip Control Tower is used to make dispute or recovery decisions.

## Weeks 2–4 rollout plan

### Week 2 — Validate data and policies

Confirm source schemas, identifiers, carrier mappings, currencies, timestamps, duplicate rules, SLA thresholds and billing policies.

Run samples through SwiftShip Control Tower and compare the results with Finance and Operations records. Any disagreement should be noted as a policy or data-mapping decision, not changed silently.

### Week 3 — Controlled operational pilot

Start with a limited group of carriers and business users.

Finance should examine billing exceptions and dispute drafts. Operations should review SLA breaches and stalled shipments. Integration owners should check rejected and quarantined records.

During this stage, the team should track how quickly an exception can be assigned, investigated and closed.

### Week 4 — Expand coverage

After the pilot is trusted, add more carriers and source feeds.

Define ownership, escalation routes, feed schedules and weekly reports. Use the executive report and audit history to review trends and open cases with the relevant teams.

## Feed outage runbook

When a source appears stale:

1. Check the latest successful receipt for the affected source.
2. Compare its age with the expected feed frequency.
3. Determine whether this is a stale file or an unverified connectivity problem.
4. Contact the source-system or carrier integration owner.
5. Preserve the last valid snapshot.
6. Do not treat missing data as zero risk.
7. Record the incident, owner and expected next update.
8. Reconcile again after a successful receipt arrives.
9. Confirm that the affected incidents clear only when the evidence supports clearance.

Historical tracking events should not be confused with proof that a live carrier connection is currently healthy.

## Quarantine correction and replay runbook

When a row is quarantined:

1. Review the exact rejection reason.
2. Identify whether the problem is a correctable value or a source-system defect.
3. Correct the value using source evidence.
4. Validate the corrected row.
5. Replay it through the normal ingestion process.
6. Confirm that duplicate and conflict checks still pass.
7. Reconcile the workspace again.
8. Confirm the financial and exception impact.
9. Record the correction in the audit history.

A correction should never overwrite the original evidence. The original rejected record and the corrected record should remain traceable.

## Thirty-day operating KPIs

The first month should track:

- Source-feed freshness by system
- Accepted, duplicate and quarantined rows
- Quarantine resolution time
- SLA breach rate by carrier and customer tier
- Billing discrepancy value
- Duplicate invoice count
- Stalled shipments by carrier
- Time from detection to owner assignment
- Time from assignment to investigation
- Time from email-draft creation to operator review
- Number of escalated cases
- Confirmed credits or recoveries
- Detected exposure compared with verified recovery

Detected exposure, approved disputes and verified recovery must remain separate measures.

## Limitations and controls

SwiftShip currently uses synthetic data for demonstration.

The application:

- Does not automatically send emails.
- Does not claim recovery without recovery evidence.
- Requires production carrier connectivity to verify live feed health.
- Uses policy assumptions for demonstration SLA penalties.
- Keeps source evidence and rejection reasons available for audit.
- Provides database-grounded assistant answers within its supported operational scope.
- Treats hypothetical savings separately from actual recovery.

## Recommendation

I recommend starting with a controlled pilot covering the three source feeds, a small carrier group and assigned Finance, Operations and Integration owners.

The first goal should be trust: confirm that the source mappings, business policies, evidence links and financial allocations agree with the teams who own the underlying data.

Once that trust is established, SwiftShip can become a control-tower workflow for detecting exceptions, assigning corrective action, preparing communications and tracking operational recovery.