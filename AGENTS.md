# SettleFlow — agent notes

Financial reconciliation & settlement operations engine. Backend-first build
order (all backend phases before any UI). Spec: `docs/writing-block.md`.
Decisions + phase plan: `docs/implementation-plan.md`.

## Commands (from `backend/`)

- Install: `pip install -e ".[dev]"`
- Test: `pytest` (spins up Postgres via testcontainers, or set `TEST_DATABASE_URL`)
- Lint: `ruff check .`  ·  Types: `mypy app`
- Migrate: `alembic upgrade head` · New migration: `alembic revision --autogenerate -m "..."`
- Run: `uvicorn app.main:app --reload` · Worker: `celery -A app.workers.celery_app worker`
- Infra: `docker compose up -d db redis` (from repo root)
- Frontend (from `frontend/`): `npm run dev` (Vite on :5173, proxies `/api` to
  :8000) · build: `npm run build` · typecheck: `npx tsc -b`

## Environment notes (this machine)

- Local Postgres runs in WSL `Ubuntu-24.04` on **localhost:5433** (5432 is taken).
  Start it with `wsl -d Ubuntu-24.04 -u root -- service postgresql start`.
- A Windows Application Control policy blocks some compiled `.pyd` wheels in
  `.venv` — SQLAlchemy's `*_cy` extensions are disabled (renamed `.pyd.blocked`,
  pure-Python fallbacks load instead), and password hashing uses stdlib
  `hashlib.scrypt` rather than argon2-cffi for the same reason.
- Docker Desktop's engine is hung; no Redis either. `localhost` resolves to
  `::1` first where a dead proxy accepts TCP but never answers — broker/socket
  timeouts in `celery_app` bound this (~10s) rather than stalling requests.
- `SETTLEFLOW_DISPATCH_MODE` (`celery`|`inline`|`disabled`) routes jobs:
  tests use `disabled` and call `process_import_job` directly; `inline` runs
  jobs synchronously in-request for demos without Redis.
- Tests use `.dev` email domains — `email-validator` rejects `.test` TLD.

## Conventions

- Money is integer `*_minor` BIGINT + `currency CHAR(3)` — never floats.
- Enums: TEXT + CHECK constraint + Python `StrEnum` (no native PG enums).
- New ORM models: register in `app/model_registry.py` (Alembic + tests depend on it).
- Errors: raise `app.core.exceptions.AppError` subclasses — never hand-build JSON errors.
- Org isolation: services take `organization_id` explicitly; cross-org reads must 404.
- Human refs (IMP-/RUN-/EXC-…) via `app.core.counters.next_reference`.
- Record identity = `normalized_reference` scoped by (org, source, provider);
  duplicates insert flagged `is_duplicate` with `duplicate_of_id`, never silently dropped.
- File rows + import counters + job completion commit in ONE transaction;
  job bookkeeping (heartbeat/fail) uses a separate session.
- Engine is pure: `EngineRecord`s in, `MatchDecision`s+`ExceptionDraft`s out.
  No DB/clock/globals; sorted iteration; `run_at` injected. Stage order:
  duplicates → reference → alias → 1:N → N:1 → fallback → classification.
- History tables order by `seq` identity column, not `created_at` — rows in
  one transaction share a timestamp.
- `transaction_settlements` legs are unique per *match* (reruns re-evidence
  the same pair); `settlement_state` dedupes by provider transaction.
- `db_session` fixture uses `join_transaction_mode="create_savepoint"` so
  production rollbacks don't destroy fixture rows.
- Frontend: design tokens live as CSS vars in `src/styles.css` (dark + light);
  semantic colors internal=cyan / provider=violet / matched=mint are the
  product language — use tokens, never raw hex. Auth = in-memory access token
  + rotating refresh cookie via `src/lib/api.ts` (silent refresh on 401).
  `Page[T]` responses are `{items, total, page, page_size}`; query params are
  `page`/`page_size` (max 200). Match items carry `transaction_id`+`record_role`
  only — hydrate via `/imports/{id}/records`.
- Hypothesis's compiled plugin is blocked — pytest disables it via addopts;
  property tests use seeded `random.Random` instead.
