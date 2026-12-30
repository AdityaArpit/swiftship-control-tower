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
