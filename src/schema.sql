-- Schema v1. UTC timestamps are ISO 8601 text. Source order IDs may be orphans.
CREATE TABLE config_version (
    version TEXT PRIMARY KEY, rules_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE ingestion_batches (
    batch_id TEXT PRIMARY KEY, source TEXT NOT NULL, fingerprint TEXT NOT NULL,
    filename TEXT NOT NULL, received_at TEXT NOT NULL, processed_at TEXT NOT NULL,
    expected_carrier TEXT, status TEXT NOT NULL, total INTEGER, accepted INTEGER,
    duplicate INTEGER, quarantined INTEGER, UNIQUE(source, fingerprint),
    CHECK ((total IS NULL AND accepted IS NULL AND duplicate IS NULL AND quarantined IS NULL)
        OR (total IS NOT NULL AND accepted IS NOT NULL AND duplicate IS NOT NULL
        AND quarantined IS NOT NULL AND min(accepted, duplicate, quarantined) >= 0
        AND total = accepted + duplicate + quarantined))
) STRICT;
CREATE TABLE ingestion_attempts (
    attempt_id TEXT PRIMARY KEY, batch_id TEXT REFERENCES ingestion_batches,
    attempted_at TEXT NOT NULL, disposition TEXT NOT NULL, message TEXT
) STRICT;
CREATE TABLE feed_receipts (
    batch_id TEXT REFERENCES ingestion_batches, carrier_code TEXT, received_at TEXT NOT NULL,
    PRIMARY KEY(batch_id, carrier_code)
) STRICT;
CREATE TABLE raw_records (
    raw_id TEXT PRIMARY KEY, batch_id TEXT NOT NULL REFERENCES ingestion_batches,
    row_index INTEGER NOT NULL CHECK(row_index >= 1), source TEXT NOT NULL,
    original_payload TEXT NOT NULL, payload_hash TEXT NOT NULL, source_record_id TEXT,
    disposition TEXT NOT NULL, reason_code TEXT, UNIQUE(batch_id, row_index)
) STRICT;
CREATE TABLE quarantine (
    quarantine_id TEXT PRIMARY KEY, raw_id TEXT UNIQUE REFERENCES raw_records,
    failed_batch_id TEXT UNIQUE REFERENCES ingestion_batches, file_evidence BLOB,
    code TEXT NOT NULL, field TEXT, reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','REPLAYED')),
    correction_payload TEXT, replayed_at TEXT, replacement_raw_id TEXT REFERENCES raw_records,
    CHECK ((raw_id IS NULL) <> (failed_batch_id IS NULL)),
    CHECK (failed_batch_id IS NULL OR file_evidence IS NOT NULL)
) STRICT;

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY, raw_id TEXT NOT NULL UNIQUE REFERENCES raw_records,
    customer_id TEXT NOT NULL, customer_name TEXT NOT NULL, customer_tier TEXT NOT NULL,
    carrier_code TEXT NOT NULL, shipment_id TEXT NOT NULL, service TEXT NOT NULL,
    order_value_cents INTEGER NOT NULL CHECK(order_value_cents >= 0),
    contracted_rate_cents INTEGER NOT NULL CHECK(contracted_rate_cents >= 0),
    original_value TEXT NOT NULL, value_currency TEXT NOT NULL, value_fx TEXT NOT NULL,
    original_rate TEXT NOT NULL, rate_currency TEXT NOT NULL, rate_fx TEXT NOT NULL,
    rule_version TEXT NOT NULL REFERENCES config_version,
    created_at TEXT NOT NULL, promised_at TEXT NOT NULL, order_status TEXT NOT NULL,
    cancelled_at TEXT, CHECK(order_status IN ('Active','Cancelled')),
    CHECK(order_status <> 'Cancelled' OR cancelled_at IS NOT NULL)
) STRICT;
CREATE INDEX orders_carrier ON orders(carrier_code, customer_tier);
CREATE TABLE tracking_events (
    event_id TEXT PRIMARY KEY, raw_id TEXT NOT NULL UNIQUE REFERENCES raw_records,
    order_id TEXT NOT NULL, carrier_code TEXT NOT NULL, status TEXT NOT NULL,
    occurred_at TEXT NOT NULL, received_at TEXT NOT NULL, location TEXT, message TEXT
) STRICT;
CREATE INDEX tracking_timeline ON tracking_events(order_id, occurred_at, event_id);
CREATE TABLE invoices (
    invoice_id TEXT PRIMARY KEY, raw_id TEXT NOT NULL UNIQUE REFERENCES raw_records,
    order_id TEXT NOT NULL, shipment_id TEXT NOT NULL, service TEXT NOT NULL,
    carrier_code TEXT NOT NULL, charge_type TEXT NOT NULL, original_amount TEXT NOT NULL,
    currency TEXT NOT NULL, fx TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK(amount_cents >= 0),
    rule_version TEXT NOT NULL REFERENCES config_version, issued_at TEXT NOT NULL,
    billing_status TEXT NOT NULL, claim_reference TEXT
) STRICT;
CREATE INDEX invoice_order ON invoices(order_id, shipment_id, service, issued_at, invoice_id);

CREATE TABLE exceptions (
    exception_id TEXT PRIMARY KEY, type TEXT NOT NULL, subtype TEXT NOT NULL,
    order_id TEXT, carrier_code TEXT, tier TEXT, severity TEXT NOT NULL,
    detected_state TEXT NOT NULL CHECK(detected_state IN ('PRESENT','CLEARED')),
    workflow_state TEXT NOT NULL DEFAULT 'OPEN'
        CHECK(workflow_state IN ('OPEN','ESCALATED','DISPUTE_APPROVED','RESOLVED')),
    first_detected_at TEXT NOT NULL, last_seen_at TEXT NOT NULL,
    evidence_json TEXT NOT NULL, facts_json TEXT NOT NULL,
    suggested_owner TEXT NOT NULL, suggested_action TEXT NOT NULL,
    rule_version TEXT NOT NULL REFERENCES config_version
) STRICT;
CREATE INDEX exception_queue ON exceptions(detected_state, type, workflow_state);
CREATE INDEX exception_order ON exceptions(order_id);
CREATE TABLE financial_impacts (
    exposure_key TEXT PRIMARY KEY, primary_exception_id TEXT NOT NULL REFERENCES exceptions,
    carrier_code TEXT, tier TEXT, category TEXT NOT NULL, amount_cents INTEGER CHECK(amount_cents >= 0),
    component_class TEXT NOT NULL CHECK(component_class IN
        ('INCURRED_PENALTY','DISPUTABLE_CHARGE','POTENTIAL','UNKNOWN')),
    primary_action TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
    calculation_json TEXT NOT NULL,
    CHECK ((component_class = 'UNKNOWN') = (amount_cents IS NULL))
) STRICT;
CREATE INDEX exposure_scope ON financial_impacts(active, carrier_code, category);
CREATE TABLE exception_impacts (
    exception_id TEXT REFERENCES exceptions, exposure_key TEXT REFERENCES financial_impacts,
    association_reason TEXT NOT NULL, PRIMARY KEY(exception_id, exposure_key)
) STRICT;
CREATE TABLE incidents (
    incident_id TEXT PRIMARY KEY, type TEXT NOT NULL, scope TEXT NOT NULL, details_json TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('OPEN','CLEARED')), first_seen TEXT NOT NULL, last_seen TEXT NOT NULL
) STRICT;
CREATE TABLE audit_log (
    audit_id TEXT PRIMARY KEY, target_type TEXT NOT NULL, target_id TEXT NOT NULL,
    action TEXT NOT NULL, actor_demo_id TEXT NOT NULL, old_state TEXT, new_state TEXT,
    notes TEXT, event_time_utc TEXT NOT NULL, metadata_json TEXT NOT NULL
) STRICT;
CREATE INDEX audit_target ON audit_log(target_type, target_id, event_time_utc);
CREATE TRIGGER raw_records_no_update BEFORE UPDATE ON raw_records
BEGIN SELECT RAISE(ABORT, 'raw_records is append-only'); END;
CREATE TRIGGER raw_records_no_delete BEFORE DELETE ON raw_records
BEGIN SELECT RAISE(ABORT, 'raw_records is append-only'); END;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER audit_log_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER config_version_no_update BEFORE UPDATE ON config_version
BEGIN SELECT RAISE(ABORT, 'config_version is append-only'); END;
CREATE TRIGGER config_version_no_delete BEFORE DELETE ON config_version
BEGIN SELECT RAISE(ABORT, 'config_version is append-only'); END;
PRAGMA user_version = 1;
