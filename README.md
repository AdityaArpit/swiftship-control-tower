# SwiftShip Control Tower

SwiftShip reconciles synthetic ERP orders, carrier events and invoices so operations and finance teams can investigate delivery failures and unsupported charges.

**Gate 3 · Local operational application** — The Streamlit app opens a preloaded demo. No credentials, seed command or external API key are needed. Public deployment is pending authorization and signed-out verification. See the [deployment checklist](docs/DEPLOYMENT.md).

![Command Center](docs/screenshots/overview.png)

## Explore the demo

1. Select a KPI, grouped action or priority row in Command Center. Compare allocated exposure by carrier, category and tier. Carrier and tier define the SLA population. Carrier alone limits the quarantine count.
2. Search for ORD-004 in [Exception Workbench](docs/screenshots/workbench.png). Compare [source evidence](docs/screenshots/evidence.png) and inspect the shared penalty. Follow the shipment link for the [timeline](docs/screenshots/shipment.png).
3. Open [Communications](docs/screenshots/communications.png) to review and download a dispute or customer update. SwiftShip sends nothing.
4. Inspect [quarantine](docs/screenshots/quality.png) in Data Hub. Choose custom imports, preview each clean source file and commit one at a time. Review updated totals and batch history. Reimport a file to record a retry without duplicating money.
5. Use the sidebar to return to the demo, confirm a reset or change the reporting cutoff. Demo and custom data are isolated per session. Reloading or restarting may discard edits. Earlier cutoffs may predate all receipts.

Read the computed [executive snapshot](docs/executive_snapshot.md) or inspect the [JSON evidence export](docs/executive_snapshot.json). All amounts represent synthetic detected exposure. Actual losses and verified recoveries are unmeasured.

## Sample downloads

| Source | Dirty demo | Clean fixture | Received | Accepted | Duplicates | Quarantined |
|---|---|---|---:|---:|---:|---:|
| ERP | [CSV](data/raw/orders.csv) | [CSV](data/clean/orders.csv) | 84 | 80 | 1 | 3 |
| Tracking | [JSON](data/raw/tracking.json) | [JSON](data/clean/tracking.json) | 317 | 313 | 1 | 3 |
| Billing | [CSV](data/raw/invoices.csv) | [CSV](data/clean/invoices.csv) | 103 | 100 | 1 | 2 |

Counts describe the dirty demo. Billing includes 82 freight records and 18 refund claims. The clean set contains one on-time order, four tracking events and one matching bill. See [source schemas](docs/SOURCE_SCHEMAS.md) and [independent cases](data/expected_cases.json).

Examples include shuffled events, repeated IDs, a conflicting webhook, invalid timestamps, missing identifiers and carrier, unknown tier and currency, malformed money, late deliveries, overdue and stalled shipments, a post-delivery contradiction, cancelled freight, duplicate billing, tolerance boundaries and unmatched records.

## Run locally

Use Python 3.12.10. In PowerShell from the repository root, run

```powershell
python3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip check
python -m streamlit run app.py
```

On Linux use python3.12 and activate with `source .venv/bin/activate`. Open the local URL printed by Streamlit. Runtime dependencies are in requirements.txt. The development manifest adds pytest.

## Foundation

- Optional CLI commands are `python -m scripts.bootstrap_demo --demo` and `python -m scripts.executive_snapshot`. The CLI database at runtime/demo.sqlite3 is independent of browser sessions.
- SQLite uses strict tables, foreign keys on actual relationships, immutable evidence and audit rows, and distinct exposure keys. Increment the rule version when changing a policy.
- Tests use temporary databases and Streamlit AppTest. CI is configured for Linux. Browser verification remains a separate check.
- Run `python -m scripts.generate_seed` to regenerate the six input files with seed 42. Expected cases are maintained separately. The demo command prints received, accepted, duplicate and quarantine counts. Exact repeats print the original counts and only add attempts.
- The demo command reconciles the local workspace. The export command uses a fresh in-memory database with only committed synthetic files. It overwrites the two executive snapshot reports and includes a new processing timestamp.
- Run `python -m pytest -q` for independent fixtures, SQL checks, scoped analytics and application journeys. Gate 3 local verification passed 70 tests. See the [command center roadmap](docs/PRODUCT_ENHANCEMENTS.md).

## Backend integration

Use `src.reconciliation.engine.import_and_reconcile` for incremental updates. For multiple source files call ingestion on each, then `reconcile(db, rules, as_of)` after commit. Construct a fresh `src.analytics.Analytics(db)` per revision or workflow change. Its summary, exceptions, top_actions and top_cases methods accept a Scope with carrier, tier and category. Use shipment(order_id) for the timeline and evidence(exception_id) for the case, raw rows and calculation. Keep raw payloads internal.

For example, ORD-004 is overdue and stalled. Its Enterprise order value of $2,000 at 5% yields one $100 component. Both cases reference SLA:ORD-004. Filtering to stalls shows the linked amount but attributes no extra dollars to this case.

See [business rules](docs/BUSINESS_RULES.md), [decisions](docs/DECISIONS.md), [product requirements](docs/PRD.md) and [technical contracts](docs/TRD.md). Use synthetic data only.
