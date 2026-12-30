# Synthetic source files

Download a set from the README or open data/raw and data/clean. Use separate workspaces for the two sets. The source selector uses orders, tracking or invoices. Only synthetic data is permitted.

Use UTF-8 with optional BOM. CSV starts with a unique header. JSON accepts an array or an object with a records or source-name array. The default limit is 2 MiB and 5,000 rows. Index 1 refers to the first logical data record after any header. Fields beyond the contract remain in raw evidence.

| Source | Required columns | Optional columns |
|---|---|---|
| orders (CSV or JSON) | order_id, customer_id, customer_name, customer_tier, carrier_code, shipment_id, order_value, currency, contracted_rate, created_at, promised_at, order_status | rate_currency, service, cancelled_at (required for Cancelled) |
| tracking (JSON) | event_id, order_id, carrier_code, status, occurred_at | received_at, location, message |
| invoices (CSV or JSON) | invoice_id, order_id, shipment_id, carrier_code, charge_type, amount, currency, issued_at, billing_status | service, claim_reference |

Aliases are orderId, eventId, invoiceId, carrierCode, currency_code, promised_delivery and promised_delivery_date. Conflicting trimmed values on aliases fail validation. Use stable case-sensitive IDs starting with a letter or digit and up to 128 ASCII letters, digits, dots, underscores, colons, slashes or hyphens. Use strings to retain leading zeros.

- Carrier C01–C04, tier Enterprise or Standard, order Active or Cancelled. Service defaults to Freight. Known enum values accept case variants.
- Event statuses are PickedUp, InTransit, Delayed, OutForDelivery and Delivered. Event occurrence and receipt require time. Missing receipt uses batch receipt. No ERP match is required.
- Freight accepts Issued or Paid. Credit requires Credit and RefundClaim requires Claim. Supply nonnegative magnitudes. A claim alone proves no recovery.
- Currency USD, EUR, GBP or INR. Rate currency defaults to order currency. Use plain decimal values with up to 16 integer and 12 fractional digits subject to SQLite cent range. Matching currency codes or € and £ prefixes are allowed. Avoid grouping separators and ambiguous symbols.
- Use ISO dates and timestamps with Z or ±HH:MM, or UTC YYYY-MM-DD HH:MM:SS. Slash dates are explicitly DD/MM/YYYY with optional HH:MM:SS. Date-only promises end at 23:59:59 UTC. Other date-only fields start at midnight. Future data remains available for snapshot filtering.

## Service integration

Call describe(source) in src.ingestion.validation for the field list. Call preview or ingest from src.ingestion.pipeline with source, file bytes, filename, receipt datetime, initialized workspace connection and rules. Never pass a visitor-provided database path. Preview reads without writes. Commit revalidates under a write lock. No mutable global workspace exists.

BatchResult includes batch_id, input_count, accepted, duplicates, quarantined, repeated, outcomes and file error. Each new row includes a one-based index, source ID, raw representation, disposition, normalized values where available, related evidence for collisions and a structured error. For repeat attempts display original counts as historical and fetch original evidence by batch_id. A failed file has unknown input count and separate bounded evidence. Correct the source selection or supply corrected bytes for a new batch.

Join quarantine.raw_id to raw_records and ingestion_batches for row provenance, or failed_batch_id directly to ingestion_batches for file failures. Source files preserve exact bytes. JSON numeric tokens are represented as decimal strings in row previews. Aggregate feed receipts by batch source and carrier, ignoring repeated attempts. Receipt time and processing time serve different purposes.
