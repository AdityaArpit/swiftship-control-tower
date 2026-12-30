# SwiftShip Control Tower — Product Requirements Document
Version 1.0 | 30 December 2026 | Status: implementation baseline
Audience: candidate, engineering agents, product reviewers
Companion: TRD.md (authoritative technical contracts)
Submission: 31 December 2026, 12:00 PM IST; target 10:30 AM IST

## 1. Product vision
SwiftShip is a fictional B2B logistics operator with three disconnected systems: ERP orders, carrier tracking webhooks and billing. The assignment describes estimated losses of $18,000/month from SLA penalties, disputes and spreadsheet work. That is context, NOT a measured baseline, target to manufacture, or guaranteed savings.

Build a public, interactive web application that converts dirty inputs into a trustworthy operational queue. An operator must answer: What broke? Which shipments and customers are affected? What money is exposed? What evidence supports that? Who owns the next step? What should I communicate? Did the correction work?

The product is a decision and recovery tool, not an autonomous payment, email or ERP modification system. All inputs are synthetic; all monetary outputs are computed by code. No reviewer login, paid API or local setup. No real customer information.

## 2. Objectives and success indicators
- Trust: every received record has an outcome; malformed records are preserved with specific reasons; repeat imports cannot duplicate business records or exposure.
- Understand: all four assigned exception types are detectable; totals roll up by carrier and type and link to source evidence.
- Act: prioritized fixes, exception ownership, ready-to-review drafts, quarantine correction/replay, action history.
- Communicate: plain English, exact IDs, timestamps, amounts and next steps; no invented facts or promised ETAs.
- Deploy: public application plus public GitHub repository, reproducible seed data and tests, documented constraints.
- Measure: synthetic monthly opportunity is visibly differentiated from actual recovered money. No invented ROI, customer savings, or production performance claims.

Product acceptance is based on behavior, not number of screens or AI buzzwords.

## 3. Personas and their decisions
| Persona | Needs during a failure | Decisions / actions |
|---|---|---|
| VP of Operations | One trustworthy view of risk, carriers, trend, and next steps | Ask assistant for a summary, assign priorities, inspect evidence, export action list |
| Operations coordinator | Which delayed or stalled shipment needs attention now? | Contact carrier, prepare customer update, escalate, record resolution |
| Finance analyst | Which bills are unsupported, duplicated or above contract? | Inspect invoice/rate and amounts, prepare/approve dispute, follow up on credits |
| Data / IT support | Which feed failed? What is invalid? Which schema changed? | Inspect original payload and batch, fix mapped field, replay, monitor backlog |
| Customer success | Accurate, timely messages without exposing internal finance data | Copy customer-safe drafts, provide next update time as an explicitly proposed/confirmed commitment |
| Reviewer / interviewer | A complete demo without credentials or setup | Reimport seed, inspect example, replay correction, view audit and verify results |

All personas use a demo workspace without authentication; do not imply production RBAC or real identity. Actual deployment would need SSO/RBAC, retention, private storage and integration credentials.

## 4. User journeys
### 4.1 Executive triage
Open Overview -> see reporting period/as-of, exposure, breach rate, overcharges, quarantine and freshness -> filter by carrier/tier/type -> see ranked corrective actions -> drill into affected exceptions -> ask Ops Assistant for an evidence-backed briefing. A zero-data or stale-feed state must be explained, never shown as a misleading healthy zero.

### 4.2 Billing dispute
Select a billing exception -> compare ERP, actual tracking, contracted rate and invoice(s) -> expand arithmetic explanation -> see burden (recoverable claim, not cash recovered) -> choose draft -> approve dispute with note -> copy/download draft for manual sending -> later mark resolved with evidence/notes. Approval is NOT proof of dispatch, reimbursement or credit receipt.

### 4.3 Customer shipment failure
Open late or stalled shipment -> see promised window and verified latest event -> identify tier and exposure -> draft carrier status/escalation request and customer update -> copy after review -> escalate -> monitor new data and re-run. Do not invent a delivery ETA or claim a cause beyond observed data.

### 4.4 Data failure
Data Quality Center -> see failed batch, orphan, unknown column, missing carrier or invalid timestamp -> review raw payload and exact error -> prepare an IT/carrier integration notice -> edit allowed values -> replay through the same validation and deduplication path -> show outcome and audit history -> reconcile updated exceptions and totals. Never remove original payload.

### 4.5 Carrier feed outage
Feed health flags missing expected batches -> identify last successfully received batch and affected carrier -> note data may be stale, not proof a shipment is stalled -> prepare carrier/IT outage draft -> use last known data with warning; inspect incoming replay/backfill -> verify freshness and resolve incident. Separately track a valid feed with a shipment lacking events.

## 5. Scope and priority
P0 = required to pass; P1 = high-value extension, after P0; P2 = optional only after deployable P0 and chosen stretch tests. Do not sacrifice handover, video or live deployment for extras.

| ID | Requirement | Priority | Acceptance |
|---|---|---|---|
| A1 | Synthetic seed data | P0 | At least 50 orders, 150 events, 50 invoices; target 80 clean unique orders, 300+ events, 100+ invoices plus explicit dirty records; deterministic generator |
| A2 | CSV/JSON ingestion and validation | P0 | ERP and ledger accept CSV/JSON; carrier accepts JSON; normalize known dates, currencies, columns, IDs; errors do not crash whole batch |
| A3 | Deduplication | P0 | Reimport same batch twice: same normalized counts, active exceptions and unique monetary total; conflicting IDs preserved as conflicts |
| A4 | Quarantine | P0 | Invalid record available with original payload, source, timestamp, exact reason and status; no silent destructive overwrite |
| B1 | SLA breach | P0 | Delivered after window or overdue undelivered; distinguish Enterprise vs Standard; exclude cancelled orders |
| B2 | Billing overcharge | P0 | Beyond tolerance, invalid cancelled charge, duplicate shipment charge; correct money calculation |
| B3 | Stalled shipment | P0 | More than 48h since last event while in transit; delivered/cancelled excluded |
| B4 | Orphan/conflict | P0 | Unknown order in tracking or ledger and contradictory statuses; orphan records remain inspectable |
| B5 | Financial reconciliation | P0 | Exact cents; exposure by category/carrier; distinguish incurred/claimed vs potential vs unknown; no double counting |
| B6 | Top 3 fixes | P0 | Rank three grouped corrective actions by unique exposure and show amounts, affected count, suggested owner and next step |
| C1 | Top 3 diagnosis | P0 | Rank individual exceptions; cite exact IDs, timestamps, and invoice/contract amounts where present; explain missing data honestly |
| C2 | Two required drafts | P0 | One carrier dispute and one customer update readily accessible; all data matches database |
| D1 | Customer handover | P0 | Candidate writes 1–2 pages with required diagnosis, savings, Day 1, Weeks 2–4 dependencies, outage/quarantine runbook and 30-day KPIs |
| L1 | Public live application | P0 | No login/API key; 4 required KPI cards, three required filters, select exception and compare ERP/tracking/invoice evidence side by side |
| X1 | Quarantine edit and replay | P1 / scored stretch | Correct malformed record, validate, replay, recalculate and audit; failure preserves original |
| X2 | Dispute approval, resolve, escalate | P1 / scored stretch | Actions persist in SQLite audit log, survive ordinary reruns, never overwrite history |
| X3 | Walkthrough video | P1 / scored stretch | 2–3 minute customer-focused video linked in README |
| X4 | Communications across all fault types | P1 / user extension | Every business exception and actionable ingestion/health fault has appropriate fact-checked draft(s); copy/download |
| X5 | Ops Assistant | P1 / user extension | Conversational, read-only evidence-backed Q&A; no paid API/key; capability boundaries and unsupported question fallback |
| X6 | Simulate dirty feed | P2 / alternative stretch | Live new deterministic dirty batch, including renamed ERP column; preview and audit result |
| X7 | Grounded LLM diagnosis | P2 / alternative stretch | Optional only; validated structured evidence and deterministic fallback on any error; no API dependency to run core |

Only up to 30 stretch marks are awarded: selected stretch features X1–X3; X6/X7 alternatives if time. X4/X5 are differentiators, not automatically extra rubric marks.

## 6. Product experience and navigation
Visual language: original desktop-first enterprise console, light background, deep navy text, teal primary, warning amber, critical red with labels (not color alone). Compact KPI cards, readable tables, clear empty/error states. No stock imagery or decorative badges needed. Responsive layouts at common laptop widths; use stacked evidence on small screens. Every amount should link to derivation or explain how to find it. A prominent 'Synthetic demo' label and reporting timestamp must remain visible.

### 6.1 Overview (default, P0)
- Four required KPI cards: total financial exposure (unique gross active data-detected exposure), SLA breach rate, identified overcharges, unresolved quarantined records. Separate potential and quantified vs unknown counts; do not confuse workflow-resolved with financially recovered.
- Filters: carrier, tier, exception category. Include Unknown options; clear all; filters visibly apply to scoped metrics and exception lists per TRD. Label denominator and scope.
- Exposure by carrier and exception type (sums reconcile to KPI), exception count and top three prioritized fixes; drill-down by action. Show count of unquantified exposures.
- Source health/freshness status and alerts for stale/failed feed; reporting date.
- Links to workbench and assistant; no hidden empty landing state.

### 6.2 Exception Workbench (P0 + P1)
- Search by exact order/event/invoice/exception ID; filter carrier/tier/type/status, sort dollar impact descending then deterministic ID.
- Queue columns: issue, order/record, carrier, tier, confidence/evidence status, impact in USD/unknown, severity, owner/next action, workflow state.
- Select a row to display exact ERP record, sorted tracking events (event vs arrival times), related billing items side by side. Show MISSING rather than inventing absent data. Include original and normalized values; formula and financial treatment.
- Present findings as observed evidence; infer operational cause only when supported. Show uncertainty and next action.
- Show available draft types, editable recipient (synthetic or placeholder) and proposed next steps; copy/download. Draft does not send.
- Stretch: approve dispute (only billing-related candidates), escalate, mark resolved with reason; show audit trail and distinguish detected vs workflow state. No claim cash recovered without verified record.

### 6.3 Shipment Explorer (P1, can be tab in Workbench)
Search or select known order; chronological timeline, promise vs actual, status, related invoices/refund claims and exceptions. Provide links back to evidence. Orphans shown in Workbench, not fabricated into shipments.

### 6.4 Data Quality Center (P0 + P1)
- Seed import at startup; ingest explicitly selected source CSV/JSON; display outcomes by batch: accepted, duplicate, quarantine, with counts reconciling to input. Exact repeated import is a no-op; show repeat attempt.
- Show raw payload (escaped, safe), normalized result, validation reasons and unresolved queue. Data quality and business exception counts are separate.
- P1 correction form with original retained, validate preview, commit replay, status + new record/evidence, audit. Correctable field values only; no editing money or database directly.
- Feed health, latest successful receipt, expected interval and data freshness, backlog threshold; show whether a fault is live demonstration or historical as-of. P2 dirty-feed simulator/button.
- All user uploads must be synthetic. File size and record limits; do not expose files to other visitors.

### 6.5 Communications Center (P1, or Workbench/Data Quality tabs)
One place to search, preview and copy/download drafts; filter by failure type, recipient role and record. Generated drafts should be reconstructible from current facts and show generation timestamp/reporting scope, subject, recipient placeholder, evidence summary, exact numbers where appropriate, action requested and next update. Keep financial details out of customer updates. Provide no auto-send or false 'sent' label.

### 6.6 Ops Assistant (P1)
A visible chat-style interface for VP and staff. Start with suggested questions and allow natural-language variants supported by deterministic query intents.
Examples:
- 'How much money is at risk?' -> total, breakdown, as-of and evidence links.
- 'Which carrier is costing us the most?' -> ranked carrier, amount and case links.
- 'What should we fix first?' -> three fixes, dollars, owners and actions.
- 'Why is ORD-1042 flagged?' -> appropriate record(s), exact supporting values and next step (ID must exist).
- 'How many enterprise shipments breached SLA?' -> count and denominator.
- 'Is the Falcon feed down?' -> source freshness and last receipt, not fabricated uptime.
- 'Draft a dispute for INV-1001' -> existing draft function.
- 'What do we do with quarantine backlog?' -> configured runbook guidance and affected batch links.

Answers derive from read-only typed query functions shared with dashboard. Show applied filters, evidence IDs and known/unknown status; avoid claiming arbitrary unrestricted language understanding. Unknown question -> explain supported capabilities and suggest a specific question; unknown ID -> say not found. No arbitrary SQL, writes, model-generated totals, invented records, or external API requirement. Optional LLM intent parsing/wording may be gated later but is not core.

### 6.7 Audit History (P1)
Chronological immutable append-only history: action, case/record ID, previous/new status, actor demo ID, timestamp, reason, correction outcome; filter and download. Successful and failed replays logged. In hosted demo, workspace is isolated per browser session and file-backed during session; reset or restart may lose changes on ephemeral host. Explicit reset with confirmation. Production requires durable storage.

## 7. Failure-response and communication catalog
The assignment mandates two emails; this section extends the product to actionable communications for every detected fault. Use one draft per issue/recipient when appropriate, with an incident summary for many records instead of spam.

| Fault | Primary owner | Draft recipient / intent | Required facts and action |
|---|---|---|---|
| Late delivery / overdue SLA | Operations | Customer update; carrier SLA inquiry | Order, promise, actual/latest event, lateness, next verified action; penalty only in carrier/internal draft |
| Invoice above contract | Finance | Carrier dispute | Invoice/order, date, normalized invoice vs rate, tolerance, excess; request corrected invoice/credit |
| Duplicate bill | Finance | Carrier duplicate charge dispute | Both invoice IDs, shipment/service, primary vs excess; request reversal of duplicate |
| Cancelled shipment billed | Finance | Carrier dispute | Order cancellation evidence/date, invoice and charge, contract policy; request verification/credit |
| Stalled shipment | Operations | Carrier status request; customer update | Latest event, cutoff time, hours since update; request tracking confirmation and revised ETA only when confirmed |
| Tracking orphan | Integration support | Carrier/IT feed correction | Event ID, unknown order ID, receive time, request mapping or ERP export check |
| Billing orphan | Finance + IT | Carrier billing verification | Invoice, unknown order, amount/currency, evidence absent; hold for verification, not confirmed recovery |
| Contradictory status / ID collision | Integration support | Data correction request | Conflicting event or record IDs, exact timestamps/values; request canonical record |
| Bad date/currency/missing field/carrier/unsupported schema | Data support | Source owner correction | Batch, record ID or row reference, field, exact validation reason, example allowed format (no private sensitive data) |
| Identical duplicate submission | Data support | Optional digest only | Batch/ID, count ignored; informational, no unnecessary incident email |
| Failed/unreadable import | Data support | ERP/IT/carrier owner | Batch and received time, parser error, supported format, request re-export; no raw secrets |
| Feed stale/outage | Integration + carrier | Carrier/IT incident notice | Last successful receipt, expected interval, as-of, scope and any uncertainty; request feed restoration/backfill |
| Quarantine backlog | Data support | IT/ERP escalation | Open count, affected sources, rate/threshold, oldest age, request triage and correction |

Draft creation is safe and non-destructive. Contact addresses are synthetic or placeholders and clearly labeled; no real emails sent. A draft should be available on every exception or actionable fault card, with at least one appropriate primary recipient. Template-generated messages must omit unavailable fields or say not available, never silently default to a fabricated zero. Draft approved != draft sent != issue resolved.

## 8. Business measurement and operational priorities
- All demo data spans a defined 30-day cohort plus clear as-of time. Compute monthly opportunity from identifiable unique components within that cohort, split disputable charges, estimated preventable SLA penalties and contingent exposure. Not all are recoverable and no savings are guaranteed. Manual work savings require customer-provided baseline and measurement; do not fabricate hours or dollars.
- Candidate chooses handover KPI targets after observing actual seed output; clearly label proposed goals vs baseline and actual. Suggested KPI definitions: SLA breach rate, validated overcharge amount identified, confirmed credits received (not measured unless entered/verified), days to resolve disputes, open quarantine count/age, feed freshness and data reconciliation coverage.
- Top fixes: group by primary corrective action (billing dispute, SLA remediation, shipment recovery, data correction), deduplicated exposure by group; rank descending and use deterministic ties. Unknown exposures remain in an operational queue.
- Severity: overdue Enterprise, high-dollar financial impact, stale operational data or conflicting terminal status may be prioritized; expose documented rule, not an unexplained ML score.

## 9. Delivery and release
### Required submission assets
1. Public GitHub repository; concise README: problem, live URL, screenshots if useful, quickstart, seeded scenario, architecture, policies/limitations, tests, walkthrough link.
2. Public live application, verified from a signed-out/fresh browser; starts with deterministic data and working P0 features; no secrets or setup.
3. PRD/TRD and business rules, reproducible dataset generator, example datasets, independently authored expected test cases, CI/tests.
4. Candidate-authored CUSTOMER_HANDOVER.md (1–2 pages). The brief explicitly says to write it yourself. Agents may provide data exports and review/checklist, not author this deliverable.
5. 2–3 minute walkthrough video if chosen for stretch.

### Phase gates (do not start optional work before P0 works)
- G0 Foundation: repo, config, README scaffold, dependency lock/requirements and test runner.
- G1 Data: seed minimums, raw evidence, quarantine, reimport and validation tests.
- G2 Rules: four exception types, exact cents, finance aggregation, known expected outcomes, idempotent recompute.
- G3 P0 app: required dashboard, three filters, side-by-side evidence, top fixes and diagnoses, two exact drafts. Deploy/smoke test early.
- G4 Stretch: replay, workflow audit then video. Add all-fault drafts and deterministic assistant after P0 is safe. If behind, reduce pages to tabs and defer X6/X7.
- G5 Release: complete candidate handover, test signed-out live link and repo, record video, clean secrets, submit before 12 PM IST; target 10:30 AM IST.

### Definition of done
All P0 acceptance criteria pass, no critical bugs, generated numbers match underlying records, every required UI control works, both public URLs open, documented caveats are visible, repo has no keys/real data, and candidate can explain/reproduce one failed record and one monetary calculation. Stretch features are submitted only if they work end-to-end.

## 10. Non-goals and limitations
No real SwiftShip system access, carrier contracts, live webhook integrations, email delivery, payments, refunds, ERP writes, production identity system, autonomous agent decisions or fleet routing. No claim that simulated outage is a real outage. No guaranteed hosting SLA, durable cloud persistence or quantified savings without customer validation. No mandatory LLM provider. No duplicate counts added to financial losses. No complicated microservice infrastructure.

## 11. Source and decisions
Source: AntBox Forward Deployed Engineer Intern take-home assignment, KIIT 2028 batch, pages 1–3. Product additions (assistant, expanded communications, incident health) are candidate-requested or proposed design choices. Sample financial rules and thresholds are configurable assumptions, not AntBox-provided contract terms. TRD defines executable behavior; if requirements conflict, assignment P0 requirements take precedence, then PRD, then TRD implementation details. Record any change in a short decision log instead of silently changing scope.
