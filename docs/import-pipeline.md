# Import Pipeline

Turns messy CSV/XLSX files into canonical `transactions` rows — with
complete error capture, deduplication, and all-or-nothing atomicity.

## Flow

```
POST /imports/{internal|provider}  (multipart file)
  → validate extension + size
  → hash content → dedupe check (same bytes = same import, 200 not 202)
  → store file content-addressed (sha256 name, .uploading tmp → rename)
  → create import row + job in one transaction → dispatch

worker: process_import_job
  → claim_job() atomic
  → resolve provider mapping (provider imports need an active rule version)
  → stream-parse rows → validate → normalize → batch insert
  → in-file + cross-import dedupe by identity
  → import_errors rows for every rejected line
  → import counters + job completion in ONE transaction
```

## Parsing

- CSV is streamed BOM-aware; XLSX via openpyxl on the open stream
  (storage files are content-named without extensions — openpyxl
  requires a stream, not a path).
- `validate_row` is a declarative field-spec table: required fields,
  coercion (amount → minor units, ISO datetimes, status vocabulary), and
  per-field error messages. Adding a column is adding a spec entry.
- Provider column mapping comes from the pinned
  `provider_rule_versions.mapping_configuration` — provider files keep
  their native headers; the mapping translates.

## Identity and deduplication

Record identity = `normalized_reference` scoped by
`(organization, source, provider)`. Three dedupe layers:

1. **File level** — identical bytes → same import row (idempotent
   re-upload).
2. **In-file** — a `_RowSink` tracks seen identity → first row wins;
   repeats insert flagged `is_duplicate=true` with `duplicate_of_id`
   pointing at the (client-side `uuid4`, not-yet-flushed) original.
   Kept for audit — never silently dropped.
3. **Cross-import** — partial unique indexes on
   `WHERE is_duplicate = false` enforce first-write-wins at the DB level
   as the final backstop under races.

## Error capture

Row-level failures never kill the file: each bad row becomes an
`import_errors` record (line number, raw values, reason). The import
finishes `completed` (clean), `completed_with_errors` (some rejected),
or `failed` (unreadable). `GET /imports/{id}/errors` exposes the list.

## Atomicity design

- The file's rows, import counters, and job completion commit in **one
  transaction** — a crash mid-file leaves nothing half-written.
- Job *bookkeeping* (heartbeat updates while processing a 100k-row
  file) runs on a separate session — heartbeats must commit without
  releasing the file transaction.
- `claim_job`'s atomic `UPDATE … WHERE status='pending'` makes duplicate
  task delivery a no-op — no distributed locks needed.
- Reprocessing a finished job returns `already_claimed` — the job row
  is the authority, not broker state.

## Failure handling

`SETTLEFLOW_DISPATCH_MODE` decouples delivery from execution:

| Mode | Behavior | Used for |
|---|---|---|
| `celery` | `send_task` to broker | Production |
| `inline` | `process_import_job` runs synchronously in-request | Demos without Redis |
| `disabled` | Job row created, never dispatched | Tests drive processing directly |

If dispatch fails (broker down), the API still returns 202 — the job row
is committed and a later sweep/retry can claim it.
