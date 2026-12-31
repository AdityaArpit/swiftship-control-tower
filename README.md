# SwiftShip Control Tower

SwiftShip’s operations team needs to see which shipments missed their promise, which invoices deserve a dispute and what to fix first. Control Tower brings synthetic ERP orders, tracking events and billing records into one investigation workspace.

**Live application** — Pending deployment and signed-out verification

**Walkthrough video** — Pending candidate recording

![Operations overview](docs/screenshots/overview7-1440.png)

## What the demo shows

At 31 December 2026 00:00 UTC, **$731.01** in quantified exposure comprises $291.01 in disputable charges, $240 in assumed incurred penalties and $200 in potential exposure. Of 74 eligible orders, 3 breached SLA (4.05%). The 15 exceptions include 3 unquantified risks. Eight rejected rows remain available for review. Verified recovery is unavailable.

| Priority | Allocated exposure | Next step |
| --- | ---: | --- |
| Dispute freight charges | $291.01 | Check the invoice pair and request a credit |
| Investigate SLA breaches | $240.00 | Compare delivery evidence with promises |
| Trace stalled shipments | $140.00 | Request current scans |

The remaining $60 is unsupported freight. Each financial component has one primary case. ORD-004 is overdue and stalled, so its $2,000 order value at 5% contributes $100 once. The linked stall adds zero. Sum **allocated_cents** in reports. Missing amounts remain unknown.

## Run locally

Use Python 3.12 with SQLite 3.37+ and JSON support. From the repository root:

```sh
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
# Linux or macOS instead
# source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q
python -m streamlit run app.py
```

Open the local address printed by Streamlit. The app seeds itself. No accounts, API keys or separate database are required. **116 tests passed** in release verification. See the [requirements audit](docs/RELEASE.md) and [deployment guide](docs/DEPLOYMENT.md). Public access remains unverified.

## Try the reviewer journey

1. Choose **Explore Interactive Demo**. Filter Overview to ExpressLink, Enterprise and billing overcharge. Reset filters, then open Exceptions and select INV-DUP. Compare ORD-012, tracking, the $100 contract and both invoices. The duplicate contributes its full $150.
2. Choose **Review Email Draft** to inspect the carrier dispute. Return to Exceptions. Approve with a reason and inspect Recovery and Audit History. Approval leaves detected exposure unchanged. Communications also provides customer updates, carrier traces and correction requests. No messages are sent.
3. In Data & Integrations → Quality, select BAD-DATE. Try the synthetic correction 2026-12-01, enter a basis and commit. The newly visible overdue order adds $40. Reset demo to restore the starting data.
4. In Failure Simulation, try Renamed ERP column, Duplicate webhook twice and Stale receipts. Inspect the receipt gap in Data & Integrations → Incidents. This workspace is independent.
5. Ask Ops Assistant “Latest event for ORD-004” or “Draft dispute INV-DUP”. Reports exports scoped CSV, JSON and PDF. The scenario calculator models hypothetical reductions only.

![Case evidence](docs/screenshots/ux-case-1440.png)
![Replay comparison](docs/screenshots/release-replay-result.png)

## How it works

```mermaid
flowchart LR
  A[ERP / tracking / billing] --> B[Parse and validate]
  B --> C[(Session SQLite)]
  B --> Q[Quarantine]
  Q -->|Reviewed replay| B
  C --> D[Reconcile and allocate cents]
  D --> E[Shared analytics and evidence]
  E --> F[Streamlit views / drafts / assistant / reports]
  F -->|Operator decisions| G[Workflow and audit]
  G --> C
```

[Dirty samples](data/raw) include 84 order rows, 317 tracking events and 103 billing rows including refund claims. Choose **Import Your Data**, stage all three [clean samples](data/clean), then select **Validate All Files**, **Commit & Reconcile** and **View Results**. Use synthetic data only. [Demo rules](docs/BUSINESS_RULES.md) define currency conversion, billing tolerance, tier penalties and the 48-hour stall threshold. These are assumptions. The scenario’s estimated monthly loss is not a measured result.

## Limits

Files are capped at 2 MiB and 5,000 rows. Session data can disappear on reload or restart. Receipts cannot establish live carrier connectivity. The assistant handles bounded read-only questions and draft preparation. There are no live integrations, verified cash receipts or production access controls. See [design decisions](docs/DECISIONS.md) and [source contracts](docs/SOURCE_SCHEMAS.md).
