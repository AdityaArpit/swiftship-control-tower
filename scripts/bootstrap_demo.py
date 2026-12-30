"""Create the local schema without resetting existing records."""

import argparse
from pathlib import Path

from src.config import ROOT, load_rules
from src.db import connection, initialize
from src.seed import seed
from src.reconciliation.engine import reconcile


def bootstrap(path: Path = ROOT / "runtime/demo.sqlite3", *, demo: bool = False) -> None:
    rules = load_rules()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connection(path) as db:
        initialize(db, rules)
        if demo:
            for name, result in zip(("orders", "tracking", "invoices"), seed(db, rules), strict=True):
                if result.error:
                    raise result.error
                print(name, result.input_count, result.accepted, result.duplicates,
                      result.quarantined, "repeat" if result.repeated else "new")
            revision = reconcile(db, rules)
            print(f"Revision {revision['revision']} at {revision['cutoff']} - "
                  f"{revision['exception_count']} cases, {revision['total_cents']} quantified USD cents")
    print(f"Schema v1 ready at {path} with {rules.version}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Import the synthetic three-source fixture")
    bootstrap(demo=parser.parse_args().demo)
