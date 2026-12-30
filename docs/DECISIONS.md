# Gate 0 decisions

Approved pre-implementation defaults, 30 December 2026. The assignment controls mandatory scope. The PRD governs product priorities and TRD §15 governs sequence.

- Gates 0–6 apply. Gate 0 bootstraps configuration and empty schema. Gate 1 imports fixtures. Basic freshness warnings belong in P0, full incidents in Gate 5.
- Use python3.12 on this machine because the legacy launcher cannot find it. Target Streamlit Community Cloud subject to runtime and public-access checks. Keep the assignment PDF local and untracked. Candidate authors the handover.
- Preserve bounded unreadable file evidence against a failed batch, with unknown row totals. Count file failures separately from quarantined rows. Record carrier-specific receipts for mixed batches. A receipt is distinct from a shipment event.
- Compare canonical business fields without generated receipt metadata. Preserve each attempt. Different content under an accepted ID is a conflict. Replay only allowlisted source corrections through ingestion. Monetary changes require corrected source imports and review, never direct exposure edits.
- One shipment per order and one Freight service by default. Store service on orders and invoices. Use occurrence and receipt at or before the UTC cutoff. Future promises are allowed on known orders. Monthly opportunity uses promise dates for penalties and invoice issue dates for charges within the cohort. Show contingent risks separately.
- Unknown financial evidence stays NULL with a reason and count. Design fixtures with evidence-rich high-impact cases. Rank actual allocations deterministically and explicitly disclose missing comparisons.
- Keep rules versioned. Changing a policy requires a new revision, a documented reason and updated tests. Use 23:59:59 UTC for date-only promises and 2 MiB for the configurable file limit.

## Gate 1

- Use an additive source_files table for exact file bytes and rule revision on fresh and existing v1 databases. Keep the no-argument bootstrap schema-only. Use --demo for explicit local seed loading. The UI remains separate.
- Compare original decimal magnitudes and currencies before FX rounding. Arrival metadata, lexical money formatting and version-derived cents do not change identity. Preserve evidence for each non-repeat batch.
- Interpret slash dates as day-first. The demo uses a snapshot receipt for the three files and separate source event receipts. Future promises are valid. Defer historical snapshot eligibility to reconciliation.
- Whole-file schema mismatches and unreadable files retain bounded bytes. Missing required values in recognizable rows remain individual quarantines. Keep ordinal row references, including for CSV records spanning lines.

## Gate 2

- Require the file receipt and effective source time at or before cutoff. Tracking also requires its own receipt. The committed demo files all arrive at the configured cutoff, so an earlier view is empty. Processing timestamps do not determine historical eligibility. Future cancellation is treated as active until effective. A known promise may be in the future.
- Use the first credible delivery and occurrence-ordered events. Contradictory terminal evidence, including a delivery ID collision, prevents definitive SLA classification. A nonterminal ID collision retains the accepted timeline and a separate unquantified case. Missing credible scans are labeled separately from stalls.
- Reconciliation replaces the current projection atomically. Keep first detection, workflow and prior cases. A cleared issue returning to detection reopens with an audit entry. High severity currently means Enterprise tier or contradictory status. Ranking uses allocated cents and stable ID, independently of severity.
- Store a lightweight revision for each changed projection and one current normalized snapshot. Repeating identical inputs adds no revision. Returning to an earlier cutoff after a different one creates a new comparison point. The first delta is unknown. History records aggregate changes, not a full copy of every earlier evidence bundle.
- Use the immutable applied FX from ingestion and the current approved reconciliation policy for penalties and tolerance. The active projection shows gross exposure as of cutoff. Monthly savings analysis and verified credits require separate evidence.

## Gate 3

- Start in an isolated preloaded demo. Keep imports in a distinct custom synthetic workspace. Each workspace remembers its own cutoff. A reset creates a fresh demo database only after confirmation.
- The Command Center and Workbench share financial filters. Shipment Explorer and Communications support all visible records. Data Hub explicitly separates cutoff-visible quality rows from complete ingestion history.
- Use the shared analytics service and reusable diagnosis text in the app and snapshot script. Use deterministic review-only dispute and shipment update templates. Never include internal freight amounts in customer updates.
- The previous empty-shell test now checks the empty custom workspace. A separate regression checks preloaded KPIs against the computed export. Gate 3 excludes workflow buttons, replay, recovery ledgers and model integrations.

## Gate 4

- Replay and simulation use an explicit outer SQLite write transaction. Normal ingestion and reconciliation own their transactions unless explicitly joined. A rejected validation creates a failed event only when submitted. Database failure rolls back the business transaction before a separate failure log is attempted. An unavailable database cannot guarantee logging.
- Each correction is a linked single-row JSON source using the existing adapters and current cutoff. Preserve original receipt, payload and rejection reason. Accepted and canonically identical corrections close the original quarantine. Replaying a closed entry returns its existing replacement. No manual overwrite of accepted records is supported.
- Restrict corrections to the reported field in the allowlist. Malformed files, ambiguous mappings, multiple errors requiring simultaneous edits and monetary source corrections require a corrected upstream export. The original rejection remains in history and is not automatically matched or closed by a separate file import.
- Only a fresh database can be designated as the simulation workspace. Start from the bundled files independently of any edits in Demo. The baseline cutoff is fixed. Each scenario has a stable source payload. Repeated files record a retry without new business records or revisions.
- Revision triggers distinguish initial loads, cutoff changes, imports, replays and simulations. Record workflow evidence in the append-only log without creating financial revisions. The demo operator label is not authentication. Session reset discards the selected workspace and its history.

## Gate 5

- Use a deterministic assistant with typed intents and a fixed service interface. User questions never become SQL or executable instructions. Render questions and answers as plain text. History is per session database and holds up to 12 exchanges. Each answer uses the current revision and workflow state when asked. Show up to ten supporting cases. Explicit carrier and tier entities override their respective filters. Immediate attention means unresolved cases with high severity or escalation.
- Extend review-only messages with carrier operations and internal correction requests. Quality messages use public rejection codes, field names and evidence references. Omit payloads and parser fragments. Customer updates exclude internal amounts, other records and arrival predictions.
- Refresh incidents within the reconciliation transaction, even for unchanged financial revisions. Key each by type and scope. Mark inactive conditions cleared and reuse the same key if they recur. The existing table retains current state and first and last timestamps, without a separate event stream for each recurrence.
- Track successful receipts with at least one accepted or duplicate record. File retries do not refresh the clock. A failed file indicator clears on a later success for that source. Rejected evidence remains independently reviewable. Unknown receipt history cannot establish staleness. Use the configured strict age limit, open-row threshold or rejection rate of the latest parsed non-repeat batch subject to the minimum size. Resolve equal receipt times by processing time and insertion order.
- The simulated reporting clock may advance one hour past the configured freshness limit. Restore it before running other scenarios. Only the marked simulation database supports this operation. Reconciliation also reassesses shipment timing. These indicators add no monetary components.
- Export only public fields from the current workspace. CSVs quote cells and escape formula prefixes on text. The financial CSV omits shared references and the exception CSV exposes both linked and allocated cents. Audit JSON includes timestamps, actions and targets across cutoffs. Executive JSON and the single-page PDF share a scoped snapshot. Scenario reductions use whole percentages of unique allocated class totals, rounded half up once per class to USD cents. Exclude unquantified risks and never post hypothetical amounts.
