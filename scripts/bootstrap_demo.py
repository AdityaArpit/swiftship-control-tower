"""Create the local schema without resetting existing records."""

from pathlib import Path

from src.config import ROOT, load_rules
from src.db import connection, initialize


def bootstrap(path: Path = ROOT / "runtime/demo.sqlite3") -> None:
    rules = load_rules()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connection(path) as db:
        initialize(db, rules)
    print(f"Schema v1 ready at {path} with {rules.version}. No seed import performed.")


if __name__ == "__main__":
    bootstrap()
