"""Import committed demo files into a caller-owned workspace."""

import sqlite3
from pathlib import Path

from src.config import ROOT, Rules
from src.ingestion.pipeline import BatchResult, ingest


def seed(db: sqlite3.Connection, rules: Rules, folder: Path = ROOT / "data/raw") -> list[BatchResult]:
    results = []
    for name in ("orders.csv", "tracking.json", "invoices.csv"):
        path = folder / name
        results.append(ingest(path.stem, path.read_bytes(), name, rules.as_of, db, rules))
    return results
