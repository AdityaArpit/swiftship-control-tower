# SwiftShip Control Tower

SwiftShip will reconcile synthetic ERP orders, carrier events and invoices so operations and finance teams can investigate delivery failures and unsupported charges.

**Gate 1 · Data reliability** — Local ingestion is available. The Streamlit shell remains an empty preview independent of the CLI database. Reconciliation, metrics, deployment and walkthrough are pending.

## Sample downloads

| Source | Dirty demo | Clean fixture | Received | Accepted | Duplicates | Quarantined |
|---|---|---|---:|---:|---:|---:|
| ERP | [CSV](data/raw/orders.csv) | [CSV](data/clean/orders.csv) | 84 | 80 | 1 | 3 |
| Tracking | [JSON](data/raw/tracking.json) | [JSON](data/clean/tracking.json) | 317 | 313 | 1 | 3 |
| Billing | [CSV](data/raw/invoices.csv) | [CSV](data/clean/invoices.csv) | 103 | 100 | 1 | 2 |

Counts describe the dirty demo. Billing includes 82 freight records and 18 refund claims. The clean set contains one on-time order, four tracking events and one matching bill. See [source schemas](docs/SOURCE_SCHEMAS.md) and [independent cases](data/expected_cases.json).

Examples include shuffled events, repeated IDs, a conflicting webhook, invalid timestamps, missing identifiers and carrier, unknown tier and currency, malformed money, late deliveries, overdue and stalled shipments, a post-delivery contradiction, cancelled freight, duplicate billing, tolerance boundaries and unmatched records. Gate 2 will evaluate the business scenarios.

## Run locally

Use Python 3.12.10. In PowerShell from the repository root, run

```powershell
python3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip check
python -m scripts.bootstrap_demo
python -m scripts.bootstrap_demo --demo
python -m pytest -q
python -m streamlit run app.py
```

On Linux use python3.12 and activate with `source .venv/bin/activate`. Open the local URL printed by Streamlit. Runtime dependencies are in requirements.txt. The development manifest adds pytest.

## Foundation

- The CLI validates the YAML policy and creates runtime/demo.sqlite3. Running it again preserves existing data. Increment the rule version when changing a policy.
- SQLite uses strict tables, foreign keys on actual relationships, immutable evidence and audit rows, and distinct exposure keys. The shell only reads configuration. It never shares the CLI database with visitors.
- Tests use temporary databases and Streamlit AppTest. CI is configured for Linux. Browser verification remains a separate check.
- Run `python -m scripts.generate_seed` to regenerate the six input files with seed 42. Expected cases are maintained separately. The demo command prints received, accepted, duplicate and quarantine counts. Exact repeats print the original counts and only add attempts.
- Gate 1 local verification passed 31 tests. See the [command center roadmap](docs/PRODUCT_ENHANCEMENTS.md).

See [business rules](docs/BUSINESS_RULES.md), [decisions](docs/DECISIONS.md), [product requirements](docs/PRD.md) and [technical contracts](docs/TRD.md). Use synthetic data only.
