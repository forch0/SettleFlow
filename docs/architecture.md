# Architecture

## Shape

Modular monolith. One deployable service, one PostgreSQL database, one
background worker tier — the smallest architecture that is honest about
the workload. Modules communicate through the database and a job queue,
never through each other's internals.

```
                    ┌─────────────────────────────────────────┐
   CSV/XLSX  ─────► │              FastAPI app                │
   REST calls ────► │  /api/v1/{providers,imports,…,reports}  │
                    └───────────────┬─────────────────────────┘
                                    │ dispatch_job()
                          jobs table│  (Celery task in prod,
                                    │   inline for demos/tests)
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │            Worker (Celery)              │
                    │  claim_job → process → complete/fail    │
                    └───────────────┬─────────────────────────┘
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │   Pure engine (no DB, no clock)         │
                    │   EngineRecord → decisions → drafts     │
                    └───────────────┬─────────────────────────┘
                                    ▼
                          PostgreSQL 16
```

## Module map (`app/modules/`)

| Module | Responsibility |
|---|---|
| `auth` | Login, refresh rotation w/ reuse detection, logout |
| `organizations` | Provisioning (org + first admin) |
| `users` | User CRUD, role management |
| `audit` | Append-only `audit_logs`, read API |
| `providers` | Provider CRUD, `provider_rule_versions` (mapping + fee config) |
| `imports` | Upload accept, parse/persist pipeline, error capture |
| `transactions` | Canonical record model + settlement state |
| `reconciliation` | Run lifecycle, result persistence, read APIs |
| `reconciliation/engine` | **Pure deterministic matching core** |
| `exceptions` | Triage queue, state machine, notes, resolutions, events |
| `settlements` | `transaction_settlements` — per-leg settlement evidence |
| `periods` | Settlement windows, governed close/reopen, `period_events` |
| `reporting` | Org-scoped aggregate read rollups |
| `workers` | Celery app, `jobs` table, atomic claim helpers, dispatch |

## The three-integrity-boundary rule

1. **HTTP boundary** — validate inputs, return error envelopes, never
   leak internals. Pydantic schemas at the edge; `AppError` subclasses
   everywhere.
2. **Job boundary** — anything slow or retryable runs as a `jobs` row
   claimed atomically (`UPDATE … WHERE status='pending'`). Duplicate
   Celery delivery is a no-op by construction.
3. **Engine boundary** — matching logic is a pure function:
   `list[EngineRecord] × EngineContext → EngineResult`. ORM adapts in,
   persistence adapts out. This is what makes determinism testable and
   rules snapshottable.

## Request flow (reconciliation example)

```
POST /reconciliation-runs
  → validate both imports finished
  → snapshot active provider rule version onto the run row
  → insert run + job in one transaction; dispatch job
POST response 202

worker: process_run_job
  → claim_job() atomic (survives duplicate delivery)
  → load transactions → EngineRecords
  → run_matching() — pure
  → persist matches + match_items + settlement legs + exceptions
  → derive settlement_state from summed legs
  → run counters + job completion in ONE transaction
```

## Configuration

`pydantic-settings` (`SETTLEFLOW_*` env). Notable operational knobs:

- `dispatch_mode`: `celery` (prod) | `inline` (demos, no Redis) |
  `disabled` (tests drive `process_*_job` directly).
- `settlement_grace_days`, `max_group_size`, `max_group_candidates` —
  engine bounds; provider `configuration` JSONB can override per provider.

## Why not microservices / async?

- The workload is batch-ish and tenant-scoped; synchronous SQLAlchemy
  gives one session model shared by web and worker paths. Async would
  force two stacks for zero measured gain (plan D-1).
- Splitting services here buys distributed-systems problems
  (idempotency, ordering, exactly-once) for no scaling need. The job
  queue + pure engine give the real benefits people want from
  microservices: isolation, retryability, and a testable core.
