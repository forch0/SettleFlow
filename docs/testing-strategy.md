# Testing Strategy

**120 tests**: unit, integration, property, and failure-matrix — all
against a real PostgreSQL, never mocks of the database.

## Layers

### Engine unit tests (`test_engine.py`)

The engine is pure, so it needs no fixtures: construct `EngineRecord`s,
call `run_matching`, assert decisions. Covers every stage — exact,
mismatch precedence, aliases, duplicates, fees, groups, fallback, grace.

### Property tests (`test_engine_properties.py`)

Seeded-PRNG generated datasets (fixed `random.Random` seeds — the
machine's App Control policy blocks Hypothesis's compiled extension, so
property coverage uses stdlib randomness with the seeds committed).
Invariants verified across seeds and shuffles:

- **Partition**: every record lands in exactly one bucket —
  matched / unmatched / duplicate. Nothing vanishes, nothing counted twice.
- **Well-formedness**: exceptions always have a type, a valid severity,
  and at least one side named.
- **Domain rules**: `missing_settlement` only for successful records.
- **Determinism**: shuffled inputs → byte-identical evidence.
- **Settlement legs**: positive amounts, valid references.

### API/integration tests

`test_auth_flow`, `test_imports`, `test_reconciliation`,
`test_exceptions`, `test_periods`, `test_org_isolation`,
`test_api`, `test_security` — full HTTP flows through the real app
(TestClient) into a real Postgres: upload → process → run → triage →
close. Shared helpers in `tests/helpers.py` build the pipeline quickly.

### Failure matrix (`test_reliability.py`)

Engine crash → run `failed` + error + job retried; missing run →
permanent job failure; retry endpoint → fresh job → success; double
claim → no-op; metrics endpoint shape; reports smoke.

## Fixture design

- **`TEST_DATABASE_URL`** or a testcontainers Postgres — same engine,
  real constraints. Schema via `Base.metadata.create_all`.
- **`db_session`** wraps each test in an outer transaction rolled back
  at teardown — isolation without recreating schema.
- **`join_transaction_mode="create_savepoint"`** is the key detail:
  service-level `commit()`/`rollback()` then operate on savepoints —
  production rollback paths restore to the last commit instead of
  destroying fixture rows, so failure paths are genuinely testable.
- `SETTLEFLOW_DISPATCH_MODE=disabled` + temp storage dir set before any
  `app` import (settings are `lru_cache`d) — tests drive
  `process_*_job` directly, no broker involved.

## What the suite proves

1. **Determinism** — the headline property, tested two ways.
2. **Atomicity** — partial writes can't happen; verified via job/retry
   tests.
3. **Idempotency** — re-uploads, replayed keys, duplicate delivery,
   reruns all exercised.
4. **Isolation** — cross-org reads 404 everywhere.
5. **Governance** — transition tables, close checks, role boundaries.
6. **Live correctness** — `smoke.py` drives the real server end to end
   (26 checks) with `dispatch_mode=inline`.

## Gaps acknowledged

- Hypothesis-native property testing is blocked locally but is a dev
  dependency — CI on Linux can enable the plugin for randomized input
  generation beyond seeded PRNG.
- k6 benchmarks ship as a harness (`benchmarks/`) — numbers go in
  `performance-results.md` after a measured run.
- No Playwright E2E — deferred until the frontend exists (Phase 8).
