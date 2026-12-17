# Reliability

The system assumes everything retries, duplicates, and crashes —
correctness comes from the design, not from luck.

## Idempotency everywhere

| Operation | Mechanism |
|---|---|
| File upload | Content hash → identical bytes return the existing import |
| Run creation | `Idempotency-Key` header → `uq_runs_idempotency` (org-scoped); replays return the original run + `deduplicated: true` |
| Job execution | Atomic `UPDATE jobs … WHERE status='pending'` claim — duplicate Celery delivery is a no-op |
| Exception creation | `uq_exceptions_identity` collapses NULL legs — a retried run can't mint duplicates |
| Settlement legs | Unique per `(match, provider_txn, txn)` |
| Rerun | New run id over same inputs; settlement dedupe by provider txn prevents double-counting |

The last line of defense is always a database constraint — application
code can race, constraints cannot.

## Job lifecycle

```
pending ──claim──► running ──► succeeded
   ▲                │
   └── retryable ───┤
                    └──► failed (non-retryable / attempts exhausted)
```

- `attempts`/`max_attempts` control retry; `last_error` preserves the
  failure; `locked_by` + `heartbeat_at` detect dead workers.
- The `jobs` table is the authority — Celery is just delivery. That's
  why `inline`/`disabled` dispatch modes work identically without a
  broker.
- Dispatch failure never fails the API call: the job row is already
  committed, a later attempt can claim it.

## Transactional boundaries

- Import: file rows + import counters + job completion = **one
  transaction**. Heartbeats use a separate session precisely so they
  don't break this.
- Run: matches + items + settlement legs + exceptions + counters + job
  completion = **one transaction**.
- Exception lifecycle writes (status + event + audit) are atomic per
  mutation.
- Failure path: rollback → re-fetch run by pre-captured id → mark
  `failed` + `last_error` → `fail_job` (retryable if attempts remain).

## Failure matrix (tested)

| Scenario | Behavior |
|---|---|
| Duplicate task delivery | `already_claimed` no-op |
| Engine crash mid-run | Run `failed` + error preserved; job returns to pending |
| Job retries exhausted | Job `failed`, visible; run retrievable via `/retry` |
| Run row missing | Job fails permanently (non-retryable) |
| Broker down at dispatch | 202 anyway — job row committed |
| Re-run same imports | New run; no double settlement counting |
| Crash mid-file | Nothing half-persisted — single transaction |

## Concurrency model

No distributed locks, no `SELECT FOR UPDATE` on business rows.
Concurrency safety comes from:

- Atomic claims (`UPDATE … WHERE status`).
- Unique constraints as backstops.
- Org-scoped counters allocated inside the writing transaction.
- Optimistic, append-only history (events/notes can't conflict).

## Graceful degradation

- `dispatch_mode` isolates the broker as a failure domain.
- Celery config bounds broker I/O (`task_publish_retry=False`, socket
  timeouts) — a dead broker fails fast instead of stalling requests.
- Malformed fee config → fee evaluation off for that run, not a crash.
- `/healthz` (process) vs `/readyz` (DB connectivity) — orchestrators
  can distinguish "alive" from "usable."

## Observability

- `X-Request-ID` propagated/generated on every request and returned in
  error envelopes.
- Prometheus `/metrics`: request counts + latency histograms labeled by
  route *template* — `/{period_id}` placeholders, never raw UUIDs, so
  cardinality stays bounded.
- Audit log: every mutating endpoint records actor, action, resource,
  and details.
