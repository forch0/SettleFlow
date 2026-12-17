# SettleFlow — Implementation Plan

Companion to `docs/writing-block.md` (the product spec). This document turns the
spec into concrete technical decisions, module designs, and a sequenced build
plan. Where the spec is silent, a decision is recorded as **D-n** so it can be
challenged or changed before implementation.

---

## 1. Architecture

Modular monolith, per spec §11. One FastAPI app, one Celery worker codebase
sharing the same modules, PostgreSQL as source of truth, Redis as Celery
broker and result backend.

```
HTTP client → FastAPI (auth, validation, org scoping) → PostgreSQL
                                               ↘ enqueue → Redis → Celery worker → PostgreSQL
```

Workers and API share domain code (normalization, matching, money). The
worker is a thin execution shell around the same services — no duplicated
business logic.

### D-1 — Sync SQLAlchemy, not async

Use synchronous SQLAlchemy 2.x (`psycopg` v3 driver). FastAPI runs sync
endpoints in a threadpool; Celery is sync anyway. An async stack would force
either two session stacks or brittle `asyncio.run` bridges inside workers for
zero real benefit at this scale — the workload is I/O-bound on Postgres, not
on socket concurrency.

### D-2 — Auth: JWT access token + rotating refresh token

- `POST /auth/login` → short-lived access JWT (15 min, `Authorization: Bearer`)
  + refresh token in an `httpOnly`, `SameSite=Lax` cookie (7 d, rotating,
  stored hashed in a `refresh_tokens` table for revocation).
- `POST /auth/logout` → revoke refresh token, clear cookie.
- `GET /auth/me` → current user + role.
- Passwords hashed with **`hashlib.scrypt`** (RFC 7914 memory-hard KDF,
  stdlib, no native deps). Parameters are embedded in the stored hash so work
  factors can be raised later; swap for argon2id if preferred.
- RBAC enforced by a FastAPI dependency (`require_role`) reading the role
  claim from the DB user record (not the token) so deactivation takes effect
  immediately.

### D-3 — IDs and human-readable references

- Primary keys: `UUID`, generated app-side (`uuid7`-style for index locality;
  `uuid4` acceptable).
- Human-facing records also get a sequential reference per organization
  (e.g. `IMP-000123`, `RUN-000045`, `EXC-001201`) via a per-org counter table
  or sequence — analysts quote these in the UI and in the spec's "exception
  reference" requirement.

### D-4 — Money: BIGINT minor units + currency exponent table

- All amounts stored as `amount_minor BIGINT`, plus `currency CHAR(3)`.
- A small `currencies` reference table (ISO-4217 subset: NGN, USD, plus a few
  common ones) carries the minor-unit exponent used to parse/format.
- Parsing converts input decimals to minor units at ingest via `Decimal`;
  arithmetic thereafter is integer-only. No floats anywhere in the financial
  path (lint rule / code review checklist item).

### D-5 — Enums as TEXT + CHECK constraints

Status/category columns are `TEXT` with `CHECK (... IN (...))` and a matching
Python `StrEnum`. Native Postgres enums make every enum change a migration;
text+CHECK keeps the same safety with far less friction.

### D-6 — File storage: local volume, content-addressed

Uploaded files go to a `storage/` volume keyed by `sha256` hash
(`storage/<org>/<sha256>`). Original filename retained in `imports`.
SHA-256 doubles as the idempotency key for re-upload detection. Storage sits
behind a thin `FileStore` interface so S3-compatible storage can replace it
later without touching import logic.

### D-7 — Job tracking mirrored in the database

Celery's result backend is not enough for the spec's "dead-letter or
failed-job visibility" requirement. Add a `jobs` table:
`id, kind, status, payload, attempts, last_error, run_id/import_id,
locked_by, heartbeat_at, created_at, updated_at`. API reads job state from
Postgres; workers update it. Celery delivers messages, the DB is the truth.

### D-8 — Concurrency control via atomic state transitions, not advisory locks alone

A run is claimed with a single atomic statement:

```sql
UPDATE reconciliation_runs
SET status = 'RUNNING', started_at = now(), worker_id = :wid
WHERE id = :run_id AND status = 'PENDING'
RETURNING id;
```

Zero rows returned → another worker owns it → the task exits (it was a
duplicate delivery). Same pattern for imports. This survives duplicate task
delivery and retry races without needing distributed locks.

### D-9 — Error envelope and pagination

- Errors: `{"error": {"code": "MACHINE_READABLE", "message": "...", "details": {...}}}`
  with matching HTTP status. All validation failures share `VALIDATION_ERROR`.
- Pagination: `?page=1&page_size=50` → `{items, total, page, page_size}`.
  Offset pagination is fine at target scale; cursor pagination is a later
  optimization for the largest tables (`transactions`, `audit_logs`).
- Idempotency: mutating import/run creation endpoints accept an
  `Idempotency-Key` header stored on the created row; replayed keys return
  the original resource.

---

## 2. Data model — deltas on spec §14

Spec §14 is the baseline. Additions needed to satisfy the rest of the spec:

| Addition | Why |
|---|---|
| `transactions.settlement_state` | §5.5 requires a tracked lifecycle (pending/partial/settled/delayed/under_investigation/reversed) derived from evidence, not payment status. |
| `transactions.fee_amount_minor`, `net_amount_minor` (nullable, provider source) | Needed for fee reconciliation without relying on `transaction_settlements`. |
| `imports.idempotency_key`, `imports.row_count_limit_hit` | §11 idempotency + bounded processing. |
| `provider_transactions` considered as `transactions` with `source='provider'` + `provider_id` | One canonical model (§6.1); avoids a parallel table the match items then can't reference uniformly. |
| `reconciliation_runs.worker_id`, `idempotency_key` | D-8 claim protocol. |
| `jobs` table | D-7. |
| `refresh_tokens`, `org_counters` | D-2, D-3. |
| `provider_mapping_profiles` inside `provider_rule_versions.mapping_configuration` JSONB | Spec already allows config JSON; mapping profiles are versioned with it. |
| `settlement_batches` (optional, lightweight) | §5.2 batch identifiers — `id, provider_id, batch_reference` — referenced by provider transactions and exceptions. |
| Indexes: `(org, normalized_reference)`, `(org, provider_id, normalized_reference)`, `(import_id)`, `(reconciliation_run_id)`, `(exception status+org)`, `(transaction_date)` for windowed fallback | §19 matching keys. |

Uniqueness constraints (the real idempotency backstop):

- `imports`: unique `(organization_id, file_hash, import_type)` → identical
  re-upload returns the existing import.
- `transactions`: unique `(organization_id, source, import_id, external_reference)`
  → retries can't double-insert the same parsed row.
- `reconciliation_match_items`: unique `(reconciliation_match_id, transaction_id, record_role)`.
- `reconciliation_exceptions`: uniqueness on
  `(reconciliation_run_id, internal_transaction_id, provider_transaction_id, exception_type)`
  so a retried run can't mint duplicate exceptions.

---

## 3. Module map (backend)

Per spec §21 layout. Responsibilities per module:

| Module | Contents |
|---|---|
| `core` | `config.py` (pydantic-settings), `database.py` (engine/session), `security.py` (JWT, argon2, role deps), `exceptions.py` (error envelope handlers), `org_scope.py` (query scoping dependency) |
| `shared` | `money.py` (minor-unit math, currency exponent), `currencies.py`, `references.py` (normalization — versioned), `pagination.py` |
| `modules/auth` | login/logout/me, refresh rotation |
| `modules/organizations`, `modules/users` | org + user CRUD, admin-only |
| `modules/providers` | provider CRUD, `provider_rule_versions` (mapping + fee config, effective dates, `created_by`) |
| `modules/imports` | upload endpoints, parsing pipeline, `import_errors`, file storage, import status/reporting |
| `modules/transactions` | canonical records, settlement-state derivation queries |
| `modules/reconciliation` | run lifecycle endpoints, engine invocation, matches/exceptions/summary/read APIs, retry |
| `modules/reconciliation/engine/` | **pure deterministic core** (below) |
| `modules/exceptions` | queue, detail, notes, assignment, transitions, resolution, history |
| `modules/settlements` | settlement tracking views, batches |
| `modules/periods` | period CRUD, close/reopen with checks + `period_events` |
| `modules/audit` | append-only `audit_logs`, read API |
| `modules/reporting` | overview/reconciliation/exceptions/settlements aggregate endpoints |
| `workers` | Celery app, task wrappers (import processing, run execution, report gen), job-table updates |

---

## 4. Reconciliation engine — design

The engine is a pure, deterministic pipeline:

```
run_id → load internal records + provider records (+ applicable rule versions)
      → normalize → dedupe/identity analysis
      → stage pipeline → outcomes + evidence + exceptions + summaries
      → single-transaction persist
```

### Determinism rules (enforced by code review + property tests)

- All iteration over candidate sets is explicitly sorted (stable key: reference,
  date, id). No dict/set iteration order may influence outcomes.
- No wall-clock reads inside matching logic; "now" is passed in.
- No floats. Rounding applied via configured currency exponent.
- Rule versions are pinned on the run at creation and snapshotted into the
  run row — config changes never retroact.

### Stage pipeline (spec §6.2) as composable matchers

Each stage is a function `(unmatched_internal, unmatched_provider, ctx) →
(list[Match], remaining_internal, remaining_provider)`. Records consumed by a
stage leave the candidate pools. Stages run in spec order 1→6.

- **Stage 1–2** (reference + financial verification): build a hash index of
  provider records by `normalized_reference`; probe per internal record.
  O(n). Financial comparison emits `EXACT_MATCH`, `FEE_ADJUSTED_MATCH`,
  `AMOUNT_MISMATCH`, `CURRENCY_MISMATCH`, or `STATUS_MISMATCH` + evidence.
- **Stage 3** (aliases): apply configured alias transforms, record the alias
  rule id in evidence.
- **Stage 4–5** (group matching): bounded, not combinatorial. Candidate
  grouping keys in priority order: (a) `settlement_batch_reference`,
  (b) provider reference prefix rule, (c) same-day window. Within a group,
  subset-sum is bounded by `max_group_size` (default ~10) and
  `max_group_candidates` (default ~500); beyond that the group is emitted as a
  `POTENTIAL_MATCH` for humans rather than searched.
- **Stage 6** (fallback): amount+currency+date-window index lookups, always
  emitted as `POTENTIAL_MATCH` (never auto-accepted).
- **Unmatched pass**: internal-only leftovers → `MISSING_SETTLEMENT` (or
  `AWAITING_SETTLEMENT`/`OVERDUE` per grace-period rule); provider-only
  leftovers → `UNKNOWN_PROVIDER_TRANSACTION`.
- **Duplicates**: detected during identity analysis (before stages) →
  `DUPLICATE_INTERNAL_RECORD` / `DUPLICATE_PROVIDER_RECORD` exceptions; the
  first-seen record stays matchable.

### Evidence

Every `Match` carries the §6.4 JSON shape: rule id, outcome, per-field
expected/observed checks, `rule_version`. Persisted on
`reconciliation_matches.evidence` JSONB. The UI renders it directly — no
re-derivation.

### Fee rules

Fee rules live in `provider_rule_versions.fee_configuration` JSONB:
`{type: fixed|percentage|fixed_plus_percentage, params, min_fee, max_fee,
rounding, applicable_txn_types, effective range}`. Evaluation:
`expected_net = gross − fee(rule)`. Outcome is `FEE_ADJUSTED_MATCH` only when
`observed_net == expected_net`; otherwise `FEE_DISCREPANCY` exception or
`AMOUNT_MISMATCH`.

### Partial & delayed settlements

`transactions.settlement_state` is derived by summing
`transaction_settlements.settled_amount_minor` per transaction:

```
settled == 0              → PENDING (or AWAITING_SETTLEMENT before any run)
0 < settled < expected    → PARTIALLY_SETTLED
settled == expected       → SETTLED
settled > expected        → OVER_SETTLED → exception (never silently allowed)
past grace period, 0      → DELAYED / MISSING_SETTLEMENT exception
```

Uniqueness constraint on `(provider transaction, transaction)` settlement
linkage prevents double-counting a settlement entry (spec §8).

---

## 5. Import pipeline

`POST /imports/internal` / `POST /imports/provider`:

1. Stream upload to disk, compute SHA-256 incrementally (bounded memory).
2. Check `(org, file_hash, import_type)` → dedupe hit returns existing import.
3. Insert `imports` row (`PENDING`) + `jobs` row → enqueue Celery task.
4. Worker claims job (D-8 pattern), parses in chunks:
   - CSV: `csv` module, chunked iteration. XLSX: `openpyxl` read-only mode.
   - Provider imports apply the provider's **active mapping profile**
     (column → canonical field) pinned at import time.
5. Row validation (Pydantic per-row model): required fields, amount parse →
   minor units, currency against `currencies`, date parse, reference non-empty.
   Failures → `import_errors` rows with `row_number` + raw data; valid rows →
   batched `INSERT ... ON CONFLICT DO NOTHING` (duplicate detection).
6. Update import counters atomically; status `COMPLETED`/`COMPLETED_WITH_ERRORS`/
   `FAILED`. All counter updates inside the same transaction as the batch
   insert so a crash never double-counts.

Limits (D-10): `max_upload_bytes` (default 50 MB), `max_rows` (default 500k)
from settings; exceeding → rejected at upload or truncated-with-error.

---

## 6. Exception lifecycle

State machine `OPEN → INVESTIGATING → {RESOLVED, ACCEPTED, ESCALATED}`
(with `ESCALATED → INVESTIGATING` allowed; `RESOLVED`/`ACCEPTED` are terminal,
reopening is a new event not a silent flip).

- Implemented as an explicit transition table validated service-side;
  every transition writes `exception_events` (previous → new, actor,
  timestamp, optional reason) in the same transaction.
- Assignment, notes, resolutions are separate append-only tables per spec —
  changing status can never erase history.
- Resolution writes `resolution_records` + terminal status + audit log entry.

---

## 7. Periods

`reconciliation_periods` lifecycle `OPEN → REVIEW_PENDING → CLOSED`
(`REOPENED` re-opens to REVIEW-like state). Close checks:

- All runs in the period are terminal.
- Outstanding exceptions must be empty **or** the closer passes an explicit
  `accept_outstanding_reason`, recorded on `period_events` and on each
  accepted exception.

Reopen requires elevated role + reason → `period_events` row. Period summary
(matched totals, settlement totals, exception counts) snapshotted into the
period row at close so history doesn't drift.

---

## 8. Frontend plan (deferred — after all backend phases)

Vite + React + TS + Mantine 7 + TanStack Query + RHF + Zod, feature-folder
layout per spec §21. Design noted now so backend API shapes are built to suit
it, but implementation waits until the backend is done.

- `lib/api.ts` — fetch wrapper: base URL, auth header injection, refresh
  retry-once on 401, error-envelope → typed `ApiError`.
- `lib/queryClient.ts` — default stale times, retry policy.
- Feature folders each own: `api.ts` (endpoints), `schemas.ts` (zod),
  `components/`, `routes/`. Query keys namespaced (`['exceptions', filters]`).
- Screens map 1:1 to spec §16 list. Build order follows backend availability:
  auth shell → imports → reconciliation → exceptions → dashboard/reports →
  periods → audit.
- Design tokens: Mantine theme override — neutral grays, one accent, dense
  tables via `Table` + compact spacing; money/date formatting helpers in
  `lib/format.ts`.

---

## 9. Infrastructure

`docker-compose.yml` services: `api` (uvicorn), `worker` (celery), `db`
(postgres:16), `redis`, `frontend` (vite dev / static build later), plus
`migrate` one-shot (alembic upgrade head). `.env.example` documents all
settings (DB URL, Redis URL, JWT secret, argon2 params, upload limits, file
storage dir).

CI (GitHub Actions): lint (`ruff`), typecheck (`mypy` on engine + shared),
pytest unit, testcontainers integration job with Postgres service, frontend
`vitest` + `tsc`. Playwright and k6 run as a separate workflow/nightly —
not on every PR initially.

---

## 10. Testing strategy — mapped to spec §18

| Spec requirement | Approach |
|---|---|
| Unit tests | `pytest`; engine tests run without DB (pure functions in/out). |
| Property tests | `hypothesis` on money math, normalization idempotence, "reprocessing identical input changes nothing", "unrelated record can't break an exact match", subset-sum correctness. |
| Integration | `testcontainers` Postgres: persistence, unique constraints, concurrent run-claim race (two threads claiming one run → exactly one succeeds), org isolation (cross-org reads return nothing). |
| Contract tests | Fixture files per provider profile (valid/missing-col/bad-type), API schema assertions on error envelope. |
| Failure tests | Worker-crash simulation via job claiming + transaction rollback tests; duplicate delivery = invoke claim twice; retry after partial batch resumes idempotently. |
| E2E | Playwright covering the 11-step workflow in §18.6. |
| Perf | `scripts/generate_dataset.py` deterministic seed → 1k/10k/100k fixtures; k6 scripts; results recorded in `docs/performance-results.md` with environment notes (per spec: no invented numbers). |

---

## 11. Build sequence — backend-first, strictly sequential

Ordering rule: **all backend phases complete before any UI work begins.**
No frontend/backend interleaving — the API surface is finished, tested, and
frozen before the UI consumes it. Phases run strictly in order; each ends
with a runnable, verified slice:

### Phase 1 — Foundation
- Repo scaffold, `pyproject.toml` (ruff/mypy/pytest config), `docker-compose`.
- Alembic + initial schema (org, users, audit, counters, refresh_tokens, jobs).
- Auth (D-2), org scoping dependency, error envelope, settings.
- Health endpoint; CI green on lint+unit.

**Verify:** `docker compose up` → login → `GET /auth/me`; integration test for
org isolation.

### Phase 2 — Import pipeline
- Providers + rule versions CRUD (needed before provider imports).
- File storage, hashing, CSV + XLSX chunked parse, validation, batch insert,
  `import_errors`, idempotent re-upload, jobs table, worker task.
- Import list/detail/records/errors endpoints.

**Verify:** fixture CSV through UI/API → counts match; re-upload dedupes;
malformed rows land in `import_errors` with correct row numbers; kill worker
mid-import → retry completes without duplicate rows.

### Phase 3 — Core engine (stages 1–3 + duplicates + evidence)
- Canonical model persistence, normalization module (versioned), engine
  pipeline skeleton, reference matching, financial verification, duplicate
  classification, evidence JSONB, run lifecycle + claim protocol, run
  endpoints + summary, retry.

**Verify:** deterministic engine unit tests; 1k-record run via worker;
concurrent-claim integration test; summary numbers match hand-computed
fixture expectations.

### Phase 4 — Advanced matching (stages 4–6, fees, settlement tracking)
- Fee config schema + evaluation, group matching with bounds, fallback,
  partial/delayed settlement states, settlement entries, grace-period config.

**Verify:** spec's ₦25k/₦500/₦24.5k fee case reproduces `FEE_ADJUSTED_MATCH`;
many-to-one ₦45k/3×₦15k case; partial settlement lifecycle; late-arrival
adjustment preserves prior run.

### Phase 5 — Exceptions
- Queue/detail/notes/assignment/transitions/resolve/history endpoints +
  state machine + event appends + audit hooks.

**Verify:** transition validation tests; history survives status changes;
full note→assign→resolve flow via API.

### Phase 6 — Periods & reproducibility
- Periods CRUD, close checks, reopen auth+reason, summary snapshot, rerun
  semantics (new run, old run untouched).

**Verify:** close blocked on open exceptions → accepted-with-reason path;
reopen audit trail; rerun produces new run id with identical inputs.

### Phase 7 — Backend reliability & QA hardening
Property tests, full failure matrix, retry/concurrency integration tests,
k6 API benchmarks at the three dataset sizes, OpenTelemetry instrumentation +
Prometheus metrics endpoint. (Playwright E2E is deferred — it needs the UI.)

**Backend is complete at the end of this phase** — every endpoint in spec §15
implemented, tested, and documented via OpenAPI.

### Phase 8 — Frontend (deferred, done after backend)
Per §8 build order; consumes the finished API surface. UI work happens only
after backend phases 1–7 are done — no interleaving.

### Phase 9 — Portfolio
Sample-data generators + expected-results fixtures, docs set from spec §21
(`architecture.md`, `reconciliation-engine.md`, `matching-rules.md`, …),
demo walkthrough, measured performance write-up.

---

## 12. Top risks and mitigations

| Risk | Mitigation |
|---|---|
| Group matching becomes exponential | Hard bounds (D-spec §6.5): batch id → same-day window → bounded subset-sum; oversized groups degrade to `POTENTIAL_MATCH`. |
| Non-deterministic matching | Engine purity rules (§4): sorted iteration, injected clock, integer math; property test asserts same-input → same-output. |
| Retry/concurrency duplicates financial rows | Atomic claim transitions (D-8) + DB unique constraints as the final backstop + `ON CONFLICT DO NOTHING` batch inserts. |
| Memory blow-up on large imports | Streaming parse, chunked batch inserts, upload/row limits (D-10). |
| Org isolation leak | Single `org_scope` dependency + integration tests asserting cross-org invisibility on every tenant-scoped endpoint. |
| Scope creep into frontend polish | Backend completes fully before UI starts; UI consumes a frozen, tested API surface. |

## 13. Open questions for you

1. **Auth transport**: JWT access + refresh-cookie (D-2) — fine, or do you
   prefer server-side sessions?
2. **Frontend in this repo or a sibling repo?** Spec §21 shows one monorepo —
   assumed yes.
3. **Currency scope** at launch: NGN+USD only, or seed a broader ISO-4217
   table?
4. Any preference on **worker stack** — Celery is mandated by the spec; flag
   now if you'd consider arq/Dramatiq instead.
