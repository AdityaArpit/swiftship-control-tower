# SwiftShip Control Tower

SwiftShip will reconcile synthetic ERP orders, carrier events and invoices so operations and finance teams can investigate delivery failures and unsupported charges.

**Gate 0 · Local foundation** — The preview displays the reporting period and empty state. No seed, connected feeds, calculated metrics, public deployment or walkthrough yet.

## Run locally

Use Python 3.12.10. In PowerShell from the repository root, run

```powershell
python3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pip check
python -m scripts.bootstrap_demo
python -m pytest -q
python -m streamlit run app.py
```

On Linux use python3.12 and activate with `source .venv/bin/activate`. Open the local URL printed by Streamlit. Runtime dependencies are in requirements.txt. The development manifest adds pytest.

## Foundation

- The CLI validates the YAML policy and creates runtime/demo.sqlite3. Running it again preserves existing data. Increment the rule version when changing a policy.
- SQLite uses strict tables, foreign keys on actual relationships, immutable evidence and audit rows, and distinct exposure keys. The shell only reads configuration. It never shares the CLI database with visitors.
- Tests use temporary databases and Streamlit AppTest. CI is configured for Linux. Browser verification remains a separate check.
- Next comes deterministic seed generation, independently specified cases and safe ingestion. Reconciliation follows before the interactive dashboard.

See [business rules](docs/BUSINESS_RULES.md), [decisions](docs/DECISIONS.md), [product requirements](docs/PRD.md) and [technical contracts](docs/TRD.md). Use synthetic data only.
