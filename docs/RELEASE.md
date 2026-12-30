# Release verification

Local Windows build from ffc2fce with layout and documentation refinements. The three-page AntBox brief controls this audit. Local means exercised in release testing, with no inference of hosted availability. Module paths start in src unless otherwise indicated. Test names omit the test_ prefix.

| Assignment requirement | Implementation and module | Test or manual evidence | View | Result and limit |
|---|---|---|---|---|
| A · three sources and minimum volumes | scripts/generate_seed.py, ingestion/adapters.py | ingestion default_and_repeats, reproduce | Data Hub | Local. 80 orders, 313 events and 100 billing records accepted, including 82 freight bills |
| A · duplicate events, unordered scans, mixed dates and money, orphans | ingestion/validation.py, reconciliation/snapshot.py | ingestion currency_and_json_wrappers, reconciliation clean_and_out_of_order, orphan_resolution_and_mismatches | Shipment Explorer, History | Local. Recognized formats only |
| A · safe repeats | ingestion/pipeline.py | ingestion default_and_repeats, atomic_failure | History, Simulation | Local. Attempts retained |
| A · exact rejection reasons and originals | ingestion/pipeline.py, replay.py | ingestion file_failure, malformed_rows_and_ambiguous_time | Quality | Local. Some errors require upstream correction |
| B · late and overdue by tier | reconciliation/shipping.py | reconciliation independent_cases, sla_round_half_up_and_future_cancellation | Workbench | Local. Assumed tier rates |
| B · excessive, cancelled and duplicate bills | reconciliation/billing.py | reconciliation independent_cases, cancellation_precedence_and_claims | Workbench | Local. Demo tolerance |
| B · in-transit stall over 48 hours | reconciliation/shipping.py | reconciliation independent_cases, cutoff_occurrence_receipt_and_missing | Workbench | Local. Missing scans alone do not establish stall |
| B · orphan tracking, billing and contradictory status | reconciliation/exposure.py | reconciliation orphan_resolution_and_mismatches, equal_time_uncertain | Workbench | Local. Three risks lack defensible amounts |
| B · code totals by type and carrier, three ranked fixes | analytics.py, reconciliation/exposure.py | reconciliation sql_source_and_rollups, rankings_and_export | Command Center | Local. Gross exposure only |
| C · top three diagnoses with exact order, times, invoice and contract | diagnosis.py, analytics.py | application drafts_and_diagnoses, reconciliation rankings_and_export | Command Center, Workbench | Local. Evidence explains detection, physical causes can remain unknown |
| C · carrier dispute and customer update, grounded facts | communications.py | application drafts_and_diagnoses, intelligence drafts | Communications | Local. Manual review and recipient required |
| D · candidate-written VP handover, one to two pages | Candidate only | No application test | Separate document | Pending. Checklist below |
| Live · four KPIs and carrier, tier and category filters | ui/overview.py, app.py | application kpis_filters_and_navigation | Command Center | Local |
| Live · any exception opens all three evidence panels | ui/shared.py, ui/investigate.py | application dashboard_drilldown, search_orphan_and_quality | Workbench | Local. Absent evidence labeled |
| Public GitHub and hosted dashboard without login or reviewer key | app.py, requirements.txt | Local startup only | Public URLs | Pending permission and signed-out checks |
| Stretch · edit and replay | replay.py | recovery_ui replay_editor | Quality | Local. Allowlisted fields |
| Stretch · live dirty feed including renamed ERP column | simulation.py | recovery_ui simulation_reset_isolation, browser | Failure Simulation | Local. Isolated workspace |
| Stretch · LLM diagnosis with grounding and fallback | No LLM integration | None | Assistant uses deterministic services | Omitted, no credit claimed |
| Stretch · approve, resolve, escalate and log | workflows.py | recovery workflow_and_submission, recovery_ui workflow_register_audit | Workbench, Audit History | Local. Session persistence |
| Stretch · linked 2–3 minute video | Candidate recording | No link supplied | README | Pending |

## Local evidence

- SQLite integrity returned ok with zero foreign key violations. Fourteen active unique components across 15 cases summed to 73,101 cents in SQL and the browser financial CSV. Carrier dollars C01 60, C02 181.01, C03 90, C04 400. Category dollars billing 291.01, SLA 240, stalls 140, orphan/conflict 60. The executive PDF rendered with the same total. The calculator and approval ledger do not change detection.
- Edge verified the four KPIs, ExpressLink $400 and combined Enterprise billing $200, INV-DUP evidence and draft, approval $150 with $731.01 still detected, BAD-DATE replay to $771.01 and seven quarantines, assistant before and after reset, independent visitor baseline, report downloads, renamed column +$25, duplicate webhook with no new exposure, repeat and stale receipt monitor. Audit inspected before and after reset.
- [Desktop](screenshots/release-1920.png), [standard](screenshots/release-1440.png), [laptop](screenshots/release-1280.png) and [mobile](screenshots/release-mobile.png) cover the landing view. Functional journeys used desktop Edge. Mobile stacks panels and can require table scrolling.
- Review covered transactional imports, replay rollback, repeat safety, file limits, rejected inputs, bound SQL parameters with fixed schema identifiers, escaped HTML and plain text evidence, CSV escaping and unsupported assistant questions. No outbound mail, generated SQL, model credentials or external data calls are required. Git history filename and common key-pattern checks found no matching sensitive files or credentials. This is a scoped review, without penetration or load testing.
- Temporary visitor databases have no cumulative quota. Public access, hosted Linux dependencies, restart behavior and production concurrency remain unverified. See [deployment steps](DEPLOYMENT.md).

## Candidate checklist only

- Personally write CUSTOMER_HANDOVER.md for the VP in one or two pages. Cover largest sources and defensible monthly opportunity assumptions, Day 1 actions, Weeks 2–4 IT and ERP dependencies, carrier interruption and quarantine backlog procedures, and measurable 30-day KPIs. Separate actual credits from exposure. Use the [computed evidence](executive_snapshot.md).
- Suggested recording sequence: 0:00–0:30 show baseline and priority actions, 0:30–1:20 investigate INV-DUP and approve, 1:20–2:05 replay BAD-DATE and inspect audit, 2:05–2:40 show the renamed column and receipt gap. Link the finished video in README.
- Be ready to debug a rejected record live. Verify both public links signed out. The candidate submits through the emailed form using the KIIT account by noon IST on 31 December 2026.
