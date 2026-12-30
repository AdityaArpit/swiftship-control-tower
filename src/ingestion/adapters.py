"""Bounded decoding. Preserve the original bytes separately from parsed rows."""

import csv
import io
import json
from decimal import Decimal
from pathlib import Path

from src.config import Rules
from .validation import Invalid, describe


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def reject_constant(value):
    raise ValueError("non-finite JSON number")


def decode(source: str, content: bytes, filename: str, rules: Rules) -> list:
    if len(content) > rules.max_file_bytes:
        raise Invalid("LIMIT_EXCEEDED", "file", "file exceeds byte limit")
    try:
        text = content.decode("utf-8-sig")
        extension = Path(filename).suffix.lower()
        if extension == ".json":
            rows = json.loads(text, object_pairs_hook=unique, parse_float=Decimal,
                              parse_int=Decimal, parse_constant=reject_constant)
            if isinstance(rows, dict):
                rows = rows.get(source, rows.get("records"))
            if not isinstance(rows, list):
                raise Invalid("SCHEMA_MISMATCH", "file", "expected a record array")
            json.dumps(rows, ensure_ascii=False, default=str).encode()
        elif extension == ".csv" and source != "tracking":
            reader = csv.reader(io.StringIO(text, newline=""), strict=True)
            header = [name.strip() for name in next(reader, [])]
            if len(set(header)) != len(header) or not all(header):
                raise Invalid("SCHEMA_MISMATCH", "header", "empty or duplicate column")
            rows = []
            for values in reader:
                rows.append(dict(zip(header, values)) if len(values) == len(header) else values)
                if len(rows) > rules.max_rows:
                    break
        else:
            raise Invalid("SCHEMA_MISMATCH", "file", "unsupported format for selected source")
    except Invalid:
        raise
    except (ValueError, csv.Error, RecursionError, ArithmeticError) as exc:
        raise Invalid("FILE_PARSE", "file", str(exc)[:180]) from None
    if len(rows) > rules.max_rows:
        raise Invalid("LIMIT_EXCEEDED", "file", "too many records")
    if not rows:
        raise Invalid("SCHEMA_MISMATCH", "file", "no records")
    spec = describe(source)
    keys = {spec["aliases"].get(k, k) for row in rows if isinstance(row, dict) for k in row}
    # Missing individual fields remain row errors. Entirely unrelated schemas fail as files.
    signature = {"orders": {"customer_id", "promised_at", "order_value"},
                 "tracking": {"event_id", "occurred_at"}, "invoices": {"invoice_id", "charge_type", "amount"}}
    if keys and not keys.intersection(signature[source]):
        raise Invalid("SCHEMA_MISMATCH", "file", f"no recognizable {source} fields")
    return rows
