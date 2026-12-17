# Database Design

PostgreSQL 16 is the source of truth. Schema is managed by Alembic;
models register in `app/model_registry.py` so autogenerate and tests see
the same metadata.

## Conventions

- **Money**: integer `*_minor` BIGINT + `currency CHAR(3)`. Never floats,
  never a single sum across currencies.
- **Enums**: TEXT + CHECK constraint + Python `StrEnum`. No native PG
  enum types — they make migrations painful for no benefit.
- **IDs**: UUIDv4 generated client-side (`uuid4()` in Python), so rows
  that must reference each other in one flush can (e.g. an in-file
  duplicate pointing at its un-flushed original).
- **Human references**: `IMP-000001`, `RUN-000001`, `EXC-…`, `PER-…` from
  `org_counters` — per-org sequences, assigned inside the transaction.
- **History ordering**: append-only tables get a `seq` IDENTITY column —
  rows written in one transaction share `created_at`, so order by `seq`.

## Core tables

### organizations, org_counters, users, refresh_tokens
Tenant root; per-org reference counters; users carry `role` read from the
DB at request time (role changes/deactivation are instant, no token
staleness). Refresh tokens are stored as families to detect reuse —
presenting a rotated-out token revokes the whole family.

### providers, provider_rule_versions
`provider_rule_versions` is the versioned config: `mapping_configuration`
(column mapping, reference aliases, status map) and `fee_configuration`
(fee rule). Imports and runs pin a version so history is reproducible
when config evolves.

### imports, import_errors
`imports` tracks file content hash (re-uploading identical bytes is a
deduplicated no-op) + status + row counters. `import_errors` captures
every rejected row with its line number and reason — the file still
completes as `completed_with_errors`.

### transactions
Canonical records for both sources. `is_duplicate` + `duplicate_of_id`
flag repeats — duplicates are *kept* (audit trail) but excluded from
matching and unique identity indexes (partial `WHERE is_duplicate =
false`). `settlement_state` is **derived** from settlement entries,
never asserted directly.

### transaction_settlements
Per-leg settlement evidence: gross/fee/net/settled amounts, currency,
settlement date, the match it came from. Unique per
`(match, provider_txn, txn)` — a rerun legitimately re-evidences the same
pair under a new match; state derivation dedupes by provider transaction.

### reconciliation_runs
The unit of work. Pins `normalization_version`,
`matching_rules_version`, `fee_rules_version`, `engine_version`, and a
full `rule_snapshot` JSONB — a completed run is replayable forever.
`uq_runs_idempotency` on (org, idempotency_key) makes POST retries safe.

### reconciliation_matches, reconciliation_match_items
A match is a decision (`match_type`, `outcome`, `matching_rule`,
`rule_version`, evidence JSONB); items link it to its N legs per side —
1:1 and group matches share one shape.

### reconciliation_exceptions, exception_events, exception_notes, exception_resolutions
The exception is the persistent operational record. `uq_exceptions_identity`
collapses NULL legs so a retried run can't mint duplicates. Events, notes,
and resolutions are append-only companions — a status change can never
erase what happened.

### reconciliation_periods, period_events
Settlement windows `[starts_at, ends_at)`; membership is derived (runs/
imports created inside). `close_summary` is frozen at close. Events log
create/review/close/reopen/outstanding-accept with actor + reason.

### jobs
Transport-independent job tracking: kind, payload, status, attempts,
`locked_by`, heartbeat. Celery is just the delivery mechanism — the jobs
table is the authority, which is why `inline`/`disabled` dispatch modes
work without Redis.

## Constraints as the safety net

Correctness under concurrency/retry comes from the schema, not from
careful code:

- Atomic job claim: `UPDATE … WHERE status='pending'` returning the row.
- Idempotency keys: unique partial indexes (`WHERE key IS NOT NULL`).
- Exception identity: unique index with `coalesce(NULL legs)`.
- Duplicate-safe transactions: partial unique indexes on
  `WHERE is_duplicate = false`.

Every rule that can be expressed as a constraint is — application code
can race; the database cannot.
