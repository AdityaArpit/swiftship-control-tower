"""SQLite lifecycle for local and isolated demo databases."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from src.config import Rules

SCHEMA = Path(__file__).with_name("schema.sql")


@contextmanager
def write(db: sqlite3.Connection, *, join: bool = False) -> Iterator[None]:
    """Own the write transaction or explicitly join an operation's transaction."""
    if join:
        if not db.in_transaction:
            raise ValueError("Expected an active operation")
        yield
        return
    if db.in_transaction:
        raise ValueError("Operation requires an idle connection")
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


@contextmanager
def connection(path: Path | str) -> Iterator[sqlite3.Connection]:
    """Close reliably. Callers use 'with db' for each write transaction."""
    db = sqlite3.connect(path, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA recursive_triggers = ON")
        yield db
    finally:
        db.close()


def initialize(db: sqlite3.Connection, rules: Rules) -> None:
    """Initialize an idle connection atomically and guard historical rule versions."""
    if db.in_transaction:
        raise RuntimeError("Bootstrap requires an idle database")
    payload = json.dumps(rules.model_dump(mode="json"), sort_keys=True)
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            # executescript would implicitly commit the active transaction.
            statement = ""
            for line in SCHEMA.read_text(encoding="utf-8").splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    db.execute(statement)
                    statement = ""
            if statement.strip():
                raise ValueError("Incomplete SQL schema")
        elif version != 1:
            raise ValueError(f"Unsupported schema version {version}")
        db.execute("CREATE TABLE IF NOT EXISTS source_files (batch_id TEXT PRIMARY KEY REFERENCES "
                   "ingestion_batches, content BLOB NOT NULL, rule_version TEXT NOT NULL REFERENCES config_version) STRICT")
        db.execute("""CREATE TABLE IF NOT EXISTS revisions (
            revision INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL, cutoff TEXT NOT NULL,
            rule_version TEXT NOT NULL REFERENCES config_version, batches_json TEXT NOT NULL,
            computed_at TEXT NOT NULL, exception_count INTEGER NOT NULL,
            total_cents INTEGER NOT NULL, delta_cents INTEGER) STRICT""")
        db.execute("CREATE TABLE IF NOT EXISTS current_snapshot (id INTEGER PRIMARY KEY CHECK(id=1), "
                   "payload TEXT NOT NULL) STRICT")
        db.execute("""CREATE TABLE IF NOT EXISTS disputes (
            exception_id TEXT PRIMARY KEY REFERENCES exceptions, exposure_key TEXT NOT NULL REFERENCES financial_impacts,
            approved_cents INTEGER NOT NULL CHECK(approved_cents>0), approved_at TEXT NOT NULL,
            submission_reference TEXT, submitted_at TEXT) STRICT""")
        if "trigger_name" not in {r[1] for r in db.execute("PRAGMA table_info(revisions)")}:
            db.execute("ALTER TABLE revisions ADD COLUMN trigger_name TEXT NOT NULL DEFAULT 'Legacy snapshot'")
        for operation in ("UPDATE", "DELETE"):
            db.execute(f"CREATE TRIGGER IF NOT EXISTS source_files_no_{operation} BEFORE {operation} "
                       "ON source_files BEGIN SELECT RAISE(ABORT, 'immutable file'); END")
        db.execute("INSERT INTO config_version(version, rules_json) VALUES (?, ?) "
                   "ON CONFLICT(version) DO NOTHING", (rules.version, payload))
        stored = db.execute("SELECT rules_json FROM config_version WHERE version = ?",
                            (rules.version,)).fetchone()[0]
        if stored != payload:
            raise ValueError("Changed rules require a new version")
