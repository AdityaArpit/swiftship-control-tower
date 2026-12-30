# SwiftShip Control Tower

SwiftShip will reconcile synthetic ERP orders, carrier events and invoices so operations and finance teams can investigate delivery failures and unsupported charges.

**Gate 2 · Reconciliation and financial intelligence** — Local ingestion, reconciliation, evidence and scoped analytics are available. The Streamlit shell remains a separate empty preview. Interactive pages and public deployment are pending.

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
python -m scripts.bootstrap_demo
python -m scripts.bootstrap_demo --demo
python -m scripts.executive_snapshot
python -m pytest -q
python -m streamlit run app.py
```

On Linux use python3.12 and activate with `source .venv/bin/activate`. Open the local URL printed by Streamlit. Runtime dependencies are in requirements.txt. The development manifest adds pytest.

## Foundation

- The CLI validates the YAML policy and creates runtime/demo.sqlite3. Running it again preserves existing data. Increment the rule version when changing a policy.
- SQLite uses strict tables, foreign keys on actual relationships, immutable evidence and audit rows, and distinct exposure keys. The shell only reads configuration. It never shares the CLI database with visitors.
- Tests use temporary databases and Streamlit AppTest. CI is configured for Linux. Browser verification remains a separate check.
- Run `python -m scripts.generate_seed` to regenerate the six input files with seed 42. Expected cases are maintained separately. The demo command prints received, accepted, duplicate and quarantine counts. Exact repeats print the original counts and only add attempts.
- The demo command reconciles the local workspace. The export command uses a fresh in-memory database with only committed synthetic files. It overwrites the two executive snapshot reports and includes a new processing timestamp.
- Gate 2 local verification passed 63 tests, including all independent scenarios, direct SQL checks and scope combinations. See the [command center roadmap](docs/PRODUCT_ENHANCEMENTS.md).

## Backend integration

Use `src.reconciliation.engine.import_and_reconcile` for incremental updates. For multiple source files call ingestion on each, then `reconcile(db, rules, as_of)` after commit. Construct a fresh `src.analytics.Analytics(db)` per revision or workflow change. Its summary, exceptions, top_actions and top_cases methods accept a Scope with carrier, tier and category. Use shipment(order_id) for the timeline and evidence(exception_id) for the case, raw rows and calculation. Keep raw payloads internal.

For example, ORD-004 is overdue and stalled. Its Enterprise order value of $2,000 at 5% yields one $100 component. Both cases reference SLA:ORD-004. Filtering to stalls shows the linked amount but attributes no extra dollars to this case.

See [business rules](docs/BUSINESS_RULES.md), [decisions](docs/DECISIONS.md), [product requirements](docs/PRD.md) and [technical contracts](docs/TRD.md). Use synthetic data only.
