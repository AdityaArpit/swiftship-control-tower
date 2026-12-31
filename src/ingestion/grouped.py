"""Session-owned staging and one transactional three-source commit."""
from dataclasses import dataclass
from datetime import datetime
import sqlite3

from src.config import Rules
from src.db import write
from src.ingestion.pipeline import BatchResult, ingest, preview
from src.ingestion.validation import utc
from src.reconciliation.engine import reconcile
from src.workflows import audit

SOURCES = ("orders","tracking","invoices")


@dataclass(frozen=True)
class Upload:
    name: str
    content: bytes


@dataclass(frozen=True)
class Review:
    revision: int
    cutoff: datetime
    version: str
    files: dict[str, Upload]
    results: dict[str, BatchResult]

    @property
    def valid(self):
        return all(not r.error and r.accepted+r.duplicates for r in self.results.values())


def validate(db: sqlite3.Connection, rules: Rules, cutoff: datetime, files: dict[str,Upload]) -> Review:
    if set(files)!=set(SOURCES):
        raise ValueError("Stage all three sources.")
    revision = db.execute("SELECT max(revision) FROM revisions").fetchone()[0]
    results = {k:preview(k,files[k].content,files[k].name,cutoff,db,rules) for k in SOURCES}
    return Review(revision,cutoff,rules.version,dict(files),results)


def commit_group(db: sqlite3.Connection, rules: Rules, cutoff: datetime,
                 files: dict[str,Upload], review: Review) -> dict:
    with write(db):
        current = db.execute("SELECT revision,cutoff FROM revisions ORDER BY revision DESC LIMIT 1").fetchone()
        if (not review.valid or review.files!=files or review.cutoff!=cutoff or review.version!=rules.version
                or current["revision"]!=review.revision or current["cutoff"]!=utc(cutoff)):
            raise ValueError("Missing, invalid or stale review. Validate all files again.")
        for source in SOURCES:
            upload = files[source]
            expected = review.results[source]
            # Recompute the pipeline fingerprint and classification under the write lock.
            actual = preview(source,upload.content,upload.name,cutoff,db,rules)
            if (actual.batch_id!=expected.batch_id or actual.error or actual.repeated!=expected.repeated
                    or (actual.accepted,actual.duplicates,actual.quarantined)!=
                    (expected.accepted,expected.duplicates,expected.quarantined)):
                raise ValueError("Source changed. Validate all files again.")
        for source in SOURCES:
            upload = files[source]
            result = ingest(source,upload.content,upload.name,cutoff,db,rules,join=True)
            if result.error:
                raise ValueError("File failed during commit.")
        after = reconcile(db,rules,cutoff,join=True,trigger="Three-source import")
        audit(db,"import","three-source","IMPORT_GROUP",str(review.revision),str(after["revision"]),
              "Validated source files", {k:r.batch_id for k,r in review.results.items()})
        return after
