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

## Environment notes (this machine)

- Local Postgres runs in WSL `Ubuntu-24.04` on **localhost:5433** (5432 is taken).
  Start it with `wsl -d Ubuntu-24.04 -u root -- service postgresql start`.
- A Windows Application Control policy blocks some compiled `.pyd` wheels in
  `.venv` — SQLAlchemy's `*_cy` extensions are disabled (renamed `.pyd.blocked`,
  pure-Python fallbacks load instead), and password hashing uses stdlib
  `hashlib.scrypt` rather than argon2-cffi for the same reason.

## Conventions

- Money is integer `*_minor` BIGINT + `currency CHAR(3)` — never floats.
- Enums: TEXT + CHECK constraint + Python `StrEnum` (no native PG enums).
- New ORM models: register in `app/model_registry.py` (Alembic + tests depend on it).
- Errors: raise `app.core.exceptions.AppError` subclasses — never hand-build JSON errors.
- Org isolation: services take `organization_id` explicitly; cross-org reads must 404.
- Human refs (IMP-/RUN-/EXC-…) via `app.core.counters.next_reference`.
