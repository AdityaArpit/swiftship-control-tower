# SwiftShip Control Tower — Technical Requirements and Implementation Specification
Version 1.0 | 30 December 2026 | Implementation baseline
Companion: PRD.md | Assignment submission: 31 December 2026, 12 PM IST

## 0. Instructions to Codex / coding agents
Read PRD.md and this file in full before touching code; inspect existing repository and tests first. Work in the ordered gates in section 15. Implement one gate at a time, not the entire application blindly. Default to the smallest architecture that fulfills acceptance criteria. Do not introduce unrequested platforms or external APIs. Do not create mock KPI calculations, hardcoded financial outputs, fake tests, fake emails or fabricated database results. All UI figures must use the same backend services.
- Do not write CUSTOMER_HANDOVER.md on the candidate's behalf; the assignment requires candidate authorship. Provide a factual export of computed results and a checklist only.
- Do not change business rules without documenting why and updating fixtures/tests. Where a detail is unspecified, adopt this spec's demo assumption and label it.
- Use synchronous Python and SQLite with explicit transactions; type hints/docstrings on core contracts; well-named small functions. Avoid service frameworks and ORMs if not needed.
- Every gate ends with actual commands run, test results, changed files, known gaps, and a clear status. Never report unverified deployment or successful tests.
- Keep production integrations explicitly out of scope. Public app uses synthetic data, no authentication, no actual email dispatch, no arbitrary SQL or external model dependency.
- Preserve user edits and existing commits; do not push/submit without user direction.

## 1. Architectural decisions
| Component | Choice | Rationale |
|---|---|---|
| Runtime | Python 3.12 | Candidate's existing workflow; choose hosting-supported Python and pin tested version |
| UI | Streamlit multipage/tabs | One public deployable app; quick operational UX |
| Data | sqlite3 + SQL | No external DB needed; exact cents, transactional writes, transparent queries |
| Validation | Pydantic v2 + explicit parsers | Structured errors, no implicit date/currency guessing |
| File adapters | Python csv/json, optionally Pandas for presentation | Preserve raw values and deterministic parsing; no float arithmetic |
| Money | Decimal parsing and integer USD cents | Avoid binary float rounding |
| Config | YAML, typed validated config | Contract assumptions, FX, time and health thresholds |
| Charts | Plotly | Interactive carrier/type breakdown |
| Tests | pytest | Table-driven, fixture/independent expected results, end-to-end service flow |
| Delivery | public GitHub + Streamlit-compatible host | No viewer login or key; verify host behavior and availability early |

Architecture: sample files / uploaded synthetic CSV/JSON -> batch adapter -> raw record evidence -> parser/validator -> normalized store OR quarantine -> reconciliation snapshot -> exposure allocation -> analytics/diagnosis/templates -> Streamlit UI. Workflow writes only through services -> append-only audit. Assistant read-only access via typed queries and existing diagnosis/draft services. No UI page implements a separate calculation.

## 2. Repository and commands
Recommended repository root:
```text
swiftship-control-tower/
  app.py                      # app shell, session bootstrap, navigation
  pages/                      # overview, workbench, shipments, data_quality, communications, assistant, audit (or tabs)
  src/
    __init__.py
    config.py
    db.py                     # connection, migrations, transaction helpers
    schema.sql
    repositories.py
    ingestion/
      adapters.py
      parsers.py
      validators.py
      pipeline.py
      quarantine.py
    reconciliation/
      engine.py
      sla.py
      billing.py
      tracking.py
      conflicts.py
      exposure.py
    analytics.py
    diagnosis.py
    communications.py
    assistant.py
    workflows.py
    incidents.py
    seed.py
  config/business_rules.yaml
  data/raw/orders.csv
  data/raw/tracking.json
  data/raw/invoices.csv
  data/expected_cases.json       # independent expectations; never computed by engine
  scripts/generate_seed.py
  scripts/bootstrap_demo.py
  scripts/simulate_dirty_feed.py # optional
  tests/
    conftest.py
    test_parsers.py
    test_ingestion.py
    test_reconciliation.py
    test_finance.py
    test_workflows.py
    test_communications.py
    test_assistant.py
    test_incidents.py
    test_end_to_end.py
  docs/PRD.md
  docs/TRD.md
  docs/BUSINESS_RULES.md
  docs/DECISIONS.md
  CUSTOMER_HANDOVER.md           # candidate-authored only
  README.md
  requirements.txt
  .streamlit/config.toml
  .github/workflows/tests.yml
  .gitignore
```
Combine tiny compatible modules if helpful, preserve boundaries. Use relative paths resolved from repository root; make Windows and Linux work. Gitignore .venv, __pycache__, .pytest_cache, local .db/.sqlite files, .env, .streamlit/secrets.toml, generated temp files; commit seed source files, not mutable runtime DB or private uploads.

Expected commands (implement and verify equivalent CLI if changed):
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m scripts.generate_seed
python -m scripts.bootstrap_demo
python -m pytest -q
python -m streamlit run app.py
```
Pin dependency versions verified during implementation. CI runs pytest from clean checkout. App should bootstrap from committed seed files automatically; no CLI prerequisite for hosted reviewer. Ensure bootstrap does not reset on each Streamlit rerun.

## 3. Data contract and assumptions
Use fictitious carriers C01 Falcon Logistics, C02 BlueLine Freight, C03 SwiftMove, C04 ExpressLink (names are scenario placeholders), customer IDs and safe example contact fields. No real data in repository or public app.
- Fixed 30-day reporting cohort: 1–30 Dec 2026 inclusive (UTC); as_of = 2026-12-31T00:00:00Z. Seed uses timestamps at/before as_of. Simulated ingestion may advance explicit demo clock; show as_of on all outputs and label synthetic receipt times. Real action/audit timestamps are separate UTC processing times.
- Fixed demonstration exchange rates to USD: USD 1.00, EUR 1.10, GBP 1.25, INR 0.012. These are not live FX rates. Store original amount/currency and applied rate/config revision. Decimal quantize ROUND_HALF_UP to cents once per input amount. Reject ambiguous symbols/currencies or thousands separators inconsistent with supported formats.
- Enterprise SLA one-time penalty = 5% order value, Standard = 2%, rounded to cents. No stacking same penalty. Invoice tolerance 100 cents; overage strictly greater than tolerance triggers full difference, not difference minus tolerance. Cancellation charge = zero unless future validated config says otherwise. No real contract is implied.
- Stalled = strictly more than 48h since most recent accepted event timestamp while active shipment is PickedUp, InTransit, Delayed, or OutForDelivery. No known tracking event => 'tracking missing' as separate data-quality incident, not proven stalled.
- Expected full carrier receipt cadence 24h; stale if strictly over 24h since last successful receipt (or known initial expected time); demo thresholds configurable. Quarantine alert if open records >= 5 or latest non-repeat batch quarantine rate >= 10% with >= 10 records. Clearly separate feed received_at health from event occurred_at.
- All normalized times UTC. Accept ISO 8601 with offset/Z, documented YYYY-MM-DD HH:MM:SS, YYYY-MM-DD, explicit day-first DD/MM/YYYY and optional time, and named month formats if tested. For date-only promise, use configured end-of-day UTC; date-only event may be rejected as insufficient precision. Naive timestamp uses declared source timezone UTC; don't infer locale. Mixed formats must be explicitly supported; ambiguous month/day dates use declared source format or quarantine rather than guessing.
- Use trimmed IDs and canonical enum mapping (case-insensitive known aliases, reject unknowns); do not fuzzy-match order IDs. Known source aliases: e.g. order_id/orderId, promised_at/promised_delivery, currency/currency_code; explicitly map renamed promised_delivery_date if present. If both aliases disagree, quarantine. Missing required columns/fields get specific errors; unknown extra fields preserved raw.
- Original source values and row index remain immutable. A structurally valid record with unknown order_id is an orphan, not invalid. Missing order ID itself is invalid.

### 3.1 Source record schemas
ERP order: order_id (required), customer_id, customer_name (synthetic), customer_tier (Enterprise/Standard), carrier_code (known), shipment_id, order_value + currency, contracted_rate + currency (or same explicitly declared), created_at, promised_at, order_status (Active/Cancelled), cancelled_at if Cancelled. One shipment per order in baseline; optional service code defaults only if explicitly configured. Missing carrier => quarantine unless explicit verified deterministic mapping exists. Currency/rate required for monetary calculations.
Tracking: event_id, order_id, carrier_code, status (PickedUp/InTransit/Delayed/OutForDelivery/Delivered), occurred_at, received_at (if absent from imported rows then use batch receipt metadata), optional location/message (synthetic). Preserve original ordering and arrival timestamp.
Billing: invoice_id, order_id, shipment_id, carrier_code, charge_type (Freight, optional RefundClaim/Credit as explicitly typed), amount, currency, issued_at, billing_status (Issued/Paid/Credit/Claim or documented enum), optional claim_reference. Baseline freight charge is per shipment/service. Refund claims are observed information, not automatically recovered credits or separate exposure; credits must be explicitly verified/linked before netting (defer netting in core; show gross and separate observed credit). Negative freight amount invalid; explicitly typed credit/refund may have positive magnitude and semantic type. Never treat refund claim as confirmed money returned.

## 4. SQLite data model (logical contract)
Use migrations or idempotent CREATE TABLE IF NOT EXISTS with schema version. Foreign keys ON for actual relationships; tracking/invoice order_id must permit legitimate orphan identifiers (no strict FK to orders). Use indexes for order_id/carrier, events time, exceptions category/status and audit target. All money amounts INTEGER cents; original amount/rate stored as TEXT Decimal. Stable IDs are strings. Derive counts with queries, not static UI state.

| Table | Core columns / constraints |
|---|---|
| config_version | version PK, serialized rules, created_at |
| ingestion_batches | batch_id PK, source, fingerprint, filename, demo received_at, processed_at, expected carrier if provided, status, total/accepted/duplicate/quarantined counters; unique(source,fingerprint) for original batch |
| ingestion_attempts | attempt_id PK, batch_id FK, timestamp, disposition (processed/repeated/rejected), message; every retry recorded |
| raw_records | raw_id PK, batch_id FK, row_index, source, original_payload TEXT, payload_hash, source_record_id nullable, disposition, reason_code; unique(batch_id,row_index); immutable payload |
| orders | order_id PK, raw_id FK, customer/tier/carrier/shipment/service fields, order_value_cents, contracted_rate_cents, original values/currencies/rates, created_at, promised_at, order_status, cancelled_at |
| tracking_events | event_id PK, raw_id FK, order_id (non-FK string), carrier_code, status, occurred_at, received_at, raw values |
| invoices | invoice_id PK, raw_id FK, order_id (non-FK string), shipment_id, carrier_code, charge_type, original_amount/currency/fx, amount_cents, issued_at, billing_status, claim_reference |
| quarantine | quarantine_id PK, raw_id FK UNIQUE, code, field, reason, status OPEN/REPLAYED, correction_payload, replayed_at, replacement_raw_id FK nullable |
| exceptions | exception_id PK stable identity, type, subtype, order_id nullable, carrier_code/tier nullable, severity, detected_state(PRESENT/CLEARED), workflow_state(OPEN/ESCALATED/DISPUTE_APPROVED/RESOLVED), first_detected_at,last_seen_at, evidence_json, facts_json, suggested_owner/action, rule_version |
| financial_impacts | exposure_key PK, primary_exception_id FK, carrier_code/tier, category, amount_cents nullable, component_class (INCURRED_PENALTY/DISPUTABLE_CHARGE/POTENTIAL/UNKNOWN), primary_action, active, calculation_json |
| exception_impacts | exception_id FK, exposure_key FK, association_reason, PK pair (support shared risk without summing twice) |
| incidents | incident_id PK stable source/carrier/fault key, type, scope, details_json, state OPEN/CLEARED, first_seen,last_seen |
| audit_log | audit_id PK, target_type, target_id, action, actor_demo_id, old_state,new_state, notes, event_time_utc, metadata_json; append only |

Optionally use views for effective order status and analytics. A source record with same ID and same normalized content is retransmission; original raw records still show evidence. If same ID different canonical payload, quarantine collision and generate conflict exception referencing both original raw records. No arbitrary last-write-wins. Legitimate corrected record with same ID as already accepted contradictory data requires reviewed explicit replacement policy; core replay cannot overwrite accepted record. If user corrects a quarantined record to a new valid ID or identical existing payload, process through normal rules and show outcome.

## 5. Ingestion algorithm
Service contract: ingest(source, file_bytes, filename, received_at, db, rules) -> BatchResult(batch_id, input_count, accepted, duplicates, quarantined, repeated, errors).
1. Enforce supported source/type, max 2 MB and 5,000 records per file (configurable). Parse CSV with encoding UTF-8/BOM, JSON array or supported object wrapper. Maintain line/row references. File parse/encoding/unknown schema failure creates batch-level quarantine evidence; retain bounded original bytes/text safely, mark batch failed; never pretend record count is known.
2. SHA256 source + exact bytes -> batch fingerprint; if already processed, add repeat attempt, return previous summary marked repeated, no new raw or normalized business records, no recomputed duplicated impact. Failed parse can be explicitly replayed/corrected or new bytes imported as new batch.
3. For each parsed record, preserve payload, run canonical alias mapping, explicit parsers, Pydantic validation. No partial coercion that hides errors. Error codes: INVALID_DATE, AMBIGUOUS_DATE, UNSUPPORTED_CURRENCY, INVALID_AMOUNT, MISSING_FIELD, UNKNOWN_CARRIER, UNKNOWN_STATUS, SCHEMA_MISMATCH, ID_CONFLICT, FILE_PARSE, LIMIT_EXCEEDED. Add exact field and rejected value/reason safely.
4. Compare canonical normalized record to existing natural key. Exact match => DUPLICATE; changed content same key => QUARANTINE + ID_CONFLICT; valid new => ACCEPTED. Distinct invoice IDs for same order/shipment/service are valid rows and possible business duplicate bills, not transport duplicates.
5. Commit raw + normalized/quarantine + batch counts atomically per batch or use savepoints per row. A systemic DB failure rolls back incomplete work and records a failed attempt without asserting accepted counts. For parseable rows: total = accepted + duplicate + quarantined. File-level failures separate. Do not silently drop rows. Reconciliation runs only after committed changes.
6. Recompute after successful import/replay via reconciliation service. Out-of-order carrier events accepted; sorting by occurred_at, then stable event_id only for presentation, contrasting conflicting equal-time statuses. Validate future timestamps against explicit reporting clock; exclude after-as_of records from snapshot and disclose.
7. Return per-row disposition, reason, IDs, batch summary. Record sanitized logs; never output stack traces or raw customer secrets in UI.

Replay service: replay_quarantine(quarantine_id, edited_payload, actor, reason) -> result. Retain original raw row, create linked replay attempt/raw record, validate using same pipeline, note errors if replay fails; leave original OPEN on failure. On accepted or identical acceptable record, mark original REPLAYED, link replacement, recompute and append audit atomically where possible. Replay of already replayed item returns safe no-op, does not double insert. Only accepted correction may clear corresponding quality alert; conflict cases remain if unresolved evidence. No direct database edits from UI.

## 6. Reconciliation engine
Contract: reconcile(db, rules, as_of) -> deterministic snapshot stats. Join normalized sources by exact order_id; shipment_id/service validate billing correspondence. Use rule functions on typed order, events, invoices.
- Filter ERP orders/events/invoices by effective timestamps known at as_of. If source event occurred after as_of, keep record stored but not use in that snapshot. Use both occurrence and receipt time if enforcing historical knowledge; baseline receipts all at/before as_of; document choice (recommended both <= as_of).
- Sort events by occurred_at, not receipt. Delivered terminal; delayed/picked statuses arriving after delivery but occurring before it are normal. Event occurring after delivered with nonterminal status, conflicting statuses at same timestamp, carrier/order mismatch, billing shipment mismatch, or delivery after cancellation = conflict. Preserve evidence. Use first credible delivery event; when conflicting evidence makes delivery untrustworthy, exclude from definitive SLA denominator and mark exposure unknown with explicit reason.
- Cancelled orders excluded from SLA/stalled. If cancellation occurs after verified delivery, flag contradictory chronology rather than suppress evidence silently. Active shipment status = latest credible chronological event.
- Stable exception IDs from deterministic key (type/subtype/order or record ID, e.g. SLA:ORD-1042, BILL:INV-101:OVERCHARGE, ORPHAN:TRACK:E-12). No timestamps/randomness in identity. Upsert detected_state PRESENT/last_seen, set missing previous detections CLEARED instead of delete; retain workflow state and audit. If a previously cleared issue reappears, reopen workflow with audited reason. If an operator manually resolved issue still present, display 'Resolved by operator / still detected' and keep data-detected exposure until evidence changes.
- Unknown tier/carrier label Unknown; do not assign fake customer or carrier. Track invalid rows in quarantine, not business exceptions unless specifically conflict.

### 6.1 SLA (SLA_BREACH)
If ERP not cancelled, promised_at <= as_of and no credible delivery as_of -> overdue if as_of > promised_at. If credible delivery > promised_at -> delivered late (include late delivered even when promise is in cohort; strict >). Delivery equal to deadline on time. SLA incurred penalty component = cents(order_value * tier rate) for delivered late and overdue (demo one-time contractual rule; call overdue penalty assessed under assumed contract, not paid). Include lateness hours, promise, delivery/latest time, tier, amount and rule.
Denominator = unique valid, noncancelled orders with promise <= as_of or credible delivered by as_of; exclude unresolved invalid terminal tracking if credibility blocks evaluation. Document exclusions. Numerator = count of breached eligible orders, same carrier/tier filter scope. Display numerator/denominator, N/A if denominator zero.

### 6.2 Billing (BILLING_OVERCHARGE)
Only Freight charges; no transport duplicate ID double count. For each known valid order and matched shipment/service/carrier, sort distinct invoice IDs by issued_at then invoice_id. Deterministic first valid freight invoice is primary in one-bill demo contract; additional full freight invoices are duplicate shipment bills. Primary charged amount > contracted_rate + tolerance -> exception with difference; exact tolerance not raised. Additional invoices -> full additional charge (do not also count above-rate difference for those invoices). Cancelled order with known contract zero cancellation fee -> full freight charge for each invoice, precedence over duplicate/above rate. Orphan/mismatched invoice -> ORPHAN_CONFLICT and unsupported charge pending verification, not simultaneous billing overcharge. Confirmed invoice status is billed, not necessarily paid. Show actual invoice status.
Proof: individual distinct freight invoice = at most one financial charge component. Rate and original FX included. Refund claims/credits separate informational fields; no automatic netting or claim counting. Do not infer multiple legitimate charges where contract says one Freight charge; baseline only.

### 6.3 Stalled (STALLED_SHIPMENT)
Eligible active noncancelled undelivered order in active tracking statuses, latest credible event <= as_of, elapsed strictly >48h. Exception shows last event and occurrence time, elapsed, carrier/tier, missing update. Potential SLA penalty = same order tier penalty, one unique exposure key. If SLA already breached, component is incurred and attributed to SLA; stalled exception still visible referencing shared key, not additional money. When no evidence for a distinct cost, show 'shared SLA exposure' or unknown, never invent another charge.

### 6.4 Orphan/conflict (ORPHAN_CONFLICT)
Orphan tracking, orphan billing, mismatched shipment/carrier, contradictory statuses, canonical ID collision. For orphan/mismatched freight invoice, potential unsupported exposure = invoice amount cents (not verified/confirmed loss). For pure tracking/status/ID conflict without financially attributable evidence, amount = NULL (unquantified) with rationale; display Unknown rather than false zero. For contradictory invoice ID collision, do not sum conflicting raw payload amounts as two legitimate invoices. Link accepted and quarantined evidence; if known amount already assigned, use same exposure key or unquantified. Missing data never invent zero values. Recompute automatically if ERP orphan is later resolved by valid order.

## 7. Financial accounting and analytics
Use exact Decimal from source strings, quantize normalized USD cents once; all aggregations integer SUM. Percent-based SLA use Decimal(order_value_cents) * rate then quantize to integer ROUND_HALF_UP. No floats for money, no LLM calculations, no UI hardcoded values.
Financial exposures are gross detected amounts, not actual cash loss or collected amounts. Each component has stable unique exposure_key, primary category and action:
- SLA:<order_id> — shared across SLA/stalled. Primary is SLA and class INCURRED_PENALTY if breached, otherwise stalled/POTENTIAL.
- FREIGHT:<invoice_id> — one primary attribution: unmatched/orphan/mismatch (potential unsupported), cancelled (disputable), duplicate (disputable), or primary above-rate (disputable).
- UNKNOWN:<exception_id> — amount NULL, no dollar sum; count separately.
Exception association can show shared amount but rollups sum only primary allocated unique keys. If type filter selects stalled, do not add a component allocated to SLA; show shared not attributed, with explicit copy. A case detail may show both gross linked and allocated amount labeled. Use active=1, detected_state PRESENT, reporting scope. Workflow state never zeroes actual detected exposure automatically.

KPI/query contract:
- total_risk_cents = SUM(active scoped known component amounts), 0 if no known values, plus unknown_count. If all unknown, label 'no quantified amount', not 'no risk'. Sum category groups = sum carrier groups = total.
- identified_overcharge_cents = sum active DISPUTABLE_CHARGE billing components (includes duplicate and cancelled billing); label billed discrepancies, not recoveries.
- sla_breach_rate as §6.1. Carrier and tier scope apply; exception-type filter intentionally does not alter shipment denominator/rate; explicitly label that behavior. If category not SLA, may show SLA KPI unchanged with scope note.
- quarantine_open_count: open unresolved rows filtered by known carrier if possible, unknown bucket included only for All/Unknown; tier/type filters do not apply to source quality metric unless known. Label scope; no unrelated silent dropping. Count batch-level failures separately.
- exception counts count unique detected IDs; workflow display separate; top fixes grouped by primary_action and sum unique keys; rank descending amount then action key, top three, count cases and owner. Top individual cases sort by allocated amount then stable ID, unknown last; ensure top 3 explanations. If fewer than three, show only available.
- Monthly opportunity: use 30-day seeded promise/charge cohort, not arbitrary extrapolation. Include quantified disputable charges likely review, incurred penalty exposure potentially preventable in future, potential risks separate; show scenario gross opportunity upper bound and no claim actual or guaranteed savings. Exclude unknown from totals. Do not multiply to force $18,000. Show if no actual confirmed recovery baseline available. Manual labor savings only after customer supplies data.

Example independent assertions: primary invoice $150 vs $100 = $50; $101 vs $100 = no exception; $101.01 -> $1.01; identical duplicate invoice ID does not change sum; second distinct freight invoice $150 -> full $150 duplicate, not $50 plus $150 for second; cancelled $80 -> $80; orphan bill $60 -> $60 potential. Order value $2,000 Enterprise -> $100 penalty; stalled + SLA share key => $100 not $200. EUR 100 at 1.10 -> 11,000 cents; original remains EUR. All are illustrative test fixtures, not dashboard outputs.

## 8. Diagnosis and communications
Use deterministic FactBundle (exception ID/type/subtype; order ID if valid; source IDs and timestamps; carrier/tier; promise/actual/latest; invoice amounts, contracted rate, FX and tolerance; impact cents/class/source; unknown fields; suggested next action; as_of; evidence refs). Build from persisted records, not from user-provided text. Top three case diagnoses cite exact IDs, dates and comparable billed/contract amounts; when no invoice or rate exists say unavailable. Describe observed reason (e.g. amount differs from contract) not unproven operational cause (e.g. driver error).

generate_diagnosis(exception_id, scope) -> text + fact bundle.
generate_draft(target_type, target_id, template_type, scope) -> structured object: draft_id or deterministic key, type, recipient_role/placeholder, subject, body, evidence_ids, generated_at, fact_snapshot_hash. Current database values only. Display preview with copy/download as .txt; no actual send. Customer-safe templates exclude carrier contract/rates and unrelated order IDs. User amendments are marked manual and no longer verified until re-render/validate; keep official computed body immutable or separately add note. Optional draft metadata in audit.

Implement template registry covering PRD §7:
- SLA_LATE and SLA_OVERDUE: carrier investigation and customer update.
- ABOVE_RATE, DUPLICATE_CHARGE, CANCELLED_BILL: carrier billing dispute.
- STALLED: carrier trace request and customer update.
- ORPHAN_TRACK, ORPHAN_BILL: source correction / invoice verification.
- STATUS_CONFLICT, ID_CONFLICT, CARRIER_MISMATCH: data correction request.
- Each validation code: source support notice (generic safe template parameterized by exact reason).
- FILE_PARSE, SCHEMA_MISMATCH: technical re-export request.
- FEED_STALE and QUARANTINE_BACKLOG: incident escalation with last receipt/count and required follow-up.
- DUPLICATE_IDENTICAL: optional grouped internal informational digest, no unnecessary send.
Minimum P0 requires two distinct example drafts always accessible: discover eligible seed billing and SLA/stalled order (rank deterministic), no fabricated example. P1 covers registry for every actionable fault. Draft subjects name issue and relevant ID, body concise facts/action requested; propose next-update commitment only as explicit placeholder or verified user entry. Do not promise replacement/refund/ETA, no real addresses or external sending.

Validation: typed fields passed to renderer, exact currency formatting from cents; tests assert expected IDs, formatted amounts and timestamps against FactBundle and database, no extra unsupported numeric assertions. If optional LLM added later, restrict it to template wording/intent from whitelisted structured evidence; verify structured response claims (ID/timestamp/amount/value field matches; reject extra unsupported claims; no arbitrary SQL); on timeout, missing key, mismatch or parse error always use deterministic draft. No model ever estimates amounts. Treat raw payload text as untrusted input, never instructions.

## 9. Ops Assistant (read-only, no credentials)
Implement conversational UI after P0 and scored stretch. The minimal assistant is deterministic, clearly labeled 'Data assistant — supported questions'; it uses intent matching and named entities (case insensitive), not pretending to be unrestricted AI. Questions and answers use same analytics and FactBundle services.
Core typed intent registry:
| Intent | Inputs | Handler |
|---|---|---|
| risk_summary | optional carrier/tier/type | analytics.summary(scope) |
| carrier_ranking | optional tier | analytics.by_carrier(scope) |
| top_fixes | optional scope | analytics.top_actions(scope) |
| order_lookup | order_id | repo/order evidence + exception facts |
| invoice_lookup | invoice_id | repo/invoice + exception facts |
| sla_rate | optional carrier/tier | analytics.sla_rate(scope) |
| open_exceptions | optional filters | repo.query_exceptions(scope) |
| quarantine_summary | optional source | analytics.quarantine(scope) |
| feed_health | optional carrier | incidents.health(scope, as_of) |
| draft_request | supported record ID, kind | communications.generate_draft(...) |
| runbook | feed stale/backlog/exception category | configured factual SOP summary |
Detect IDs via exact patterns and existing DB lookup, carrier names via known alias map, tier via enum, intent via keywords/synonyms. Ambiguous question -> ask which carrier/ID or offer supported actions. Default filters inherit visible assistant scope, not hidden previous UI state; show scope in response. Allow session chat history and limited follow-up context (last resolved ID only if unambiguous). Return title, narrative, structured metrics/table, evidence refs, as_of, limitations. Link to Workbench/Quality selection where feasible. Unsupported/unknown ID -> explicit no-match. No arbitrary user SQL, shell, write, sending, file reading, hallucinated explanation, or customer-sensitive disclosure. Never use raw question to construct SQL; parameterized handlers only. Limit question length, session history; safe escaping.
Optional LLM only after core reliable, provider explicitly configured by developer, server-side key only, schema-constrained intent selection and same handler; no reviewer key, no external API requirement. Deterministic fallback on missing/failed service. Do not use API to generate handover.

## 10. Incidents, operational actions and recovery
Feed health uses source/carrier-specific batch receipts, not tracking event time. Compute last successful non-repeat receipt (define successes as parsed valid batch with accepted/duplicate rows; failed or all-quarantine batch not success) for configured expected feeds. Stale if threshold exceeded; if never seen, Unknown/Not connected until expected start; show age and known scope. A stale feed can make SLA/stalled evidence incomplete; warn prominently, don't erase previously detected exceptions.
Backlog incident uses unresolved quarantine count and latest batch rate threshold; expose earliest receipt, affected source/carrier, counts. Stable incident IDs prevent multiplying on refresh; upsert/open, close condition when freshness/backlog restored. Incidents are operational indicators, not additional dollar losses by default.
Workflow service action(exception_id, action, actor, note) with transaction:
- OPEN -> DISPUTE_APPROVED only eligible billing/unsupported charge, approved manually; no actual message sent.
- OPEN or DISPUTE_APPROVED -> ESCALATED; ESCALATED -> DISPUTE_APPROVED if eligible; OPEN/ESCALATED/DISPUTE_APPROVED -> RESOLVED with required reason.
- RESOLVED -> OPEN optional explicit reason; invalid transition rejected; double click same state no-op, audit no duplicate action. Reconciliation preserves workflow; if data still flags resolved case show warning. Workflow resolution is not verified recovery. No destructive deletion of logs.
- Audit stores demo actor, old/new, reason, UTC processing time, target, evidence/config refs. Append only from service. Incident notes/replay outcomes use same audit mechanism.
UI must offer draft and next action before resolution. If actual credit received is unavailable show N/A, not $0 actual recovery. Keep runbook guidance simple: check freshness, notify source owner, validate backfill, replay, verify totals and freshness, record evidence.

## 11. UI integration contracts
All data pages receive a current session DB and rules; cache only immutable seed/config, do not cache mutable query results without invalidation. Bootstrap new isolated browser-session SQLite file from seed baseline once; persist throughout ordinary session reruns, include audit log. Use app-owned fresh temp path generated server-side, no user path input. Explicit reset -> recreate session baseline, with confirmation. Local CLI db file may persist; hosted ephemeral disk/session restart may reset. Do not guarantee durability across restarts; production requires durable private DB and authenticated users. No cross-visitor shared mutable state.
- Overview: required KPI labels and scope note, by-carrier and by-type charts, top fixes, freshness and unknown impact warning. Empty results and missing denominator gracefully handled.
- Workbench: clickable/selectable single row, exact search, filters, sort, ERP/tracking/invoice side-by-side raw and normalized evidence, formula, drafts, actions. Mobile may stack panels. No hardcoded examples used as actual results.
- Shipment explorer: can be a tab within Workbench. Data Quality: file uploader, source selection, batch result, exact reasons, edit/replay, incident drafts. Audit: read-only chronological list with filter. Communications and Assistant may be tabs rather than separate pages if deadline requires.
- Every button executes real service call and displays success/failure from result. No fake filters, download links or inert actions. Do not build aesthetic extras until functionality tested.
- Render untrusted text escaped (no unsafe HTML injection), use parameterized queries, size limits, no secrets. Access local filesystem only through server-controlled temp/seed paths; do not expose unrelated files. Limit session temp retention and document demo reset.

## 12. Dataset generation and known ground truth
Deterministic seed integer (e.g. 42) and fixtures. Generate >=80 valid unique ERP orders, >=300 structurally valid tracking records and >=100 structurally valid billing records, plus dirty rows; final accepted unique minimum 50/150/50. Four carriers, both tiers, USD/EUR/GBP/INR, varied values and status. All fictional. Deliberately set dates within reporting cohort. Tracking row arrival order shuffled; preserve opened receipt timestamp consistent with intended out-of-order cases. Provide exact ID naming and independent expected_cases.json authored from fixture construction, not querying reconciliation.
Include named, independent scenarios:
1. Healthy on-time delivered with correct bill; no exception.
2. Enterprise late; Standard late; deadline equality; overdue undelivered; not-yet-due.
3. Stalled at 48h (no) and 48h+1s (yes); overdue + stalled shared exposure.
4. Above-rate invoice, exact tolerance, 1 cent beyond tolerance, mixed currency; duplicate same event ID and same invoice ID; distinct duplicate shipment invoices; cancelled shipment invoice; claim not automatically counted.
5. Orphan tracking and orphan invoice; add corresponding valid ERP row later -> orphan clears/reclassifies.
6. Out-of-order older arrival after delivered (not conflict), true post-delivered contradictory state, same event ID changed content collision.
7. Invalid date, missing carrier, unknown currency, missing required field, alias conflict, malformed file, renamed ERP column mapping.
8. Feed stale vs recent batch with old shipment events; quarantine backlog and resolution.
For each fixture record expected normalized disposition, exception types/subtypes, explicit known cents and unique component keys or unknown. Assert sample fixtures independently; do not make seed generation rely on rule engine to determine expected answer. Include at least one example for every draft template family and all four exceptions. Show dataset report (counts, intentional faults) in README. Do not force loss to $18k.
Optional dirty simulator: push a new deterministic numbered batch (not overwrite original) with mixed faults and renamed promised_delivery_date column. Same pipeline; show before/after counts, test repeat behavior, audit simulation action. Locked demo clock advancement only when explicit; do not silently change reporting cohort.

## 13. Verification and acceptance matrix
| Test ID | Scenario | Expected |
|---|---|---|
| T-A1 | Seed twice | same content/fingerprint; minimum accepted counts |
| T-A2 | Reimport twice | normalized counts, exposure, cases unchanged; repeat attempt visible |
| T-A3 | Invalid fields + malformed whole file | explicit row/batch quarantine, raw preserved, no crash |
| T-A4 | Same key same content vs changed | duplicate vs ID_CONFLICT, no overwrite |
| T-A5 | Known rename vs unknown required column | known accepted; unknown quarantined; no silent assumption |
| T-B1 | SLA equal, late, overdue/not due, cancellation | strict boundary and eligible rate correct; tier penalty correct |
| T-B2 | Stalled exact threshold and +1s | only >48h active qualifies |
| T-B3 | Older event received late / true terminal conflict | delivered retained for older event; true conflict flagged |
| T-B4 | Orphans | retained, evidence available; later ERP resolves |
| T-B5 | FX, decimal rounding, tolerance | expected cents, exact comparison; no float |
| T-B6 | Duplicate/cancelled bill | single attribution per invoice; no double count |
| T-B7 | SLA + stalled | one exposure key, primary SLA; totals reconcile |
| T-B8 | Unknown exposure | NULL plus explanation/count, no fabricated dollars |
| T-B9 | Rollups and filters | carrier/type sums match total, unknown appears, defined denominator |
| T-C1 | Top 3 fixes vs cases | independently ranked, deterministic ties, correct amounts |
| T-C2 | Drafts/diagnoses | exact facts, no ETA invented; customer-safe fields; missing evidence explicit |
| T-X1 | Replay invalid/valid/repeat | preserve raw, failures logged; correct resolves, no duplicate |
| T-X2 | Workflow and rerun | valid transitions, invalid rejected, state/history retained, money not erased |
| T-X3 | Feed outage/backlog | thresholds, no duplicate incidents, correct clear |
| T-X4 | Assistant | same KPI as UI, exact ID lookup, unsupported question and unsafe instruction fallback |
| T-X5 | Fault coverage | every detected actionable type maps to appropriate draft family |
| T-E2E | Fresh demo import -> reconcile -> case -> draft -> approve -> replay -> audit | real data updates and exact totals |
| T-UI | Browser smoke | public signed-out app opens; filters work; clickable evidence shows actual DB; no API/login; no crash |

Unit tests use temporary in-memory or file DB per fixture; do not mutate committed seed or session DB. Integration tests verify unique constraints and transactions. Add actual Streamlit browser smoke or AppTest if installed/tested without blocking deployment. Test manually at laptop width. No requirement for impressive test count; correctness of critical cases matters.

## 14. Release, security and documentation
README: concise problem and live URL, how reviewer navigates, quickstart, sample data explanation, actual test command/results (no invented badge), architecture, decision assumptions, limitations, demo reset behavior, walkthrough link. Include independent financial example and source-to-exception walkthrough. No assignment PDF redistribution unless permitted. 
Provide computed factual report (KPI/rollups/top fixes/top cases with IDs and formula, cohort, unknowns, as_of) for candidate to write handover. Handover checklist only: 1–2 pages, VP language, monthly opportunity assumptions, Day 1, IT/ERP access Weeks 2–4, feed failure and quarantine runbook, measurable 30-day KPIs. Candidate authors actual doc.
Deploy early using supported Streamlit host; verify runtime and requirements match, repository public, app public and no auth/API key. Check clean browser, no stack traces, working filters/evidence/drafts. Verify restart behavior and honestly label ephemeral storage. If host fails, use another permitted host with same application. No keys, .env, real emails, customer data or mutable SQLite committed. Public uploads limited to synthetic content; ensure demo session isolation. No email sending or ERP writes. Submit only after candidate verifies links and file handover/video.

## 15. Implementation sequence and hard gates
Timeboxes are estimates, not guarantees. Stop optional work if P0 not stable. Target submission by 10:30 AM IST 31 Dec, deadline 12:00 PM IST. A compact working single page is acceptable.

| Gate | Target effort | Deliverables | Exit criteria |
|---|---:|---|---|
| 0 | 20 min | repo init, requirements, skeleton, docs, config/schema | clean test skeleton and bootstrap import works |
| 1 | 90 min | seed generator, independent fixtures, normalized DB, ingestion, quarantine | T-A1–A5 pass; inspect raw and batch counts |
| 2 | 100 min | rule functions, stable exception IDs, exposures and analytics | T-B1–B9, C1 pass; direct SQL/fixture totals cross-check |
| 3 | 120 min | Streamlit overview/workbench, quality view, diagnosis/two drafts, public early deployment | P0 requirements across A/B/C/live, T-C2 and manual smoke; candidate begins handover using computed report |
| 4 | 75 min | replay, status transitions/audit | T-X1/X2 and end-to-end; scored stretch features work |
| 5 | 60–90 min | fault email registry, feed/backlog incidents, Ops Assistant | T-X3–X5; deterministic fallback; defer optional if unstable |
| 6 | 75 min | README, candidate-written handover, video, deployment verification, final QA | test all, public links, complete rubric and signed-out check |
Allow buffer for debugging and review. If time tight: combine views, rely on template logic, prefer video over unnecessary dirty simulator, skip X6/X7. Never omit P0. Keep one meaningful commit per gate, report actual tests and gaps; no giant undocumented rewrite.

## 16. Traceability and interview readiness
Assignment A -> ingestion/schema tests; B -> reconciliation/analytics tests; C -> diagnoses and exact drafts; D -> candidate handover checklist and calculated report; live -> app smoke; stretch -> replay, audit, video. PRD has full requirement-to-feature acceptance table.
Candidate should be able to explain in plain English:
- Why raw records and quarantine are separate from normalized data.
- Why a retransmission and a second distinct billing invoice are different.
- Why out-of-order tracking is not necessarily conflict.
- How deterministic timezone, FX and tolerance rules work.
- How an exact exposure key avoids double counting SLA/stalled.
- Why a missing amount is unknown, not zero.
- What approval/resolve statuses mean vs actual recovery.
- How the assistant gets facts without an LLM or arbitrary database access.
- What does and does not persist in public demo, and what production IT needs.

Live debugging exercise: intentionally malformed date -> inspect reason -> correct -> replay -> show normalized row -> reconcile -> verify effect and audit; separately inspect an invoice and calculate cents by hand. Do not conceal limitations or claim live integrations.

## 17. Source and assumptions
AntBox Forward Deployed Engineer Intern assignment, pages 1–3 (mandatory data, rules, dollar calculations, 2 emails, self-authored handover, public dashboard, optional stretches). This specification adds configurable contract rules, deterministic chatbot, incident handling, draft coverage and demo isolation; these are project decisions, not requirements explicitly given by AntBox. If evaluator clarifies a rule, document it in DECISIONS.md and update configuration, fixtures and tests consistently.
