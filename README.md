# SettleFlow

**Financial Reconciliation & Settlement Operations Engine**

SettleFlow automates payment settlement reconciliation: it ingests internal
transaction records and external provider settlement reports, applies
deterministic multi-stage matching, accounts for fees and partial
settlements, surfaces explainable evidence for every decision, and provides
an auditable workflow for investigating and resolving financial exceptions.

> Every financial record is accounted for, every reconciliation decision is
> explainable, and every resolution is traceable.

The full product spec lives in [`docs/writing-block.md`](docs/writing-block.md);
engineering decisions and the build plan live in
[`docs/implementation-plan.md`](docs/implementation-plan.md).

## Stack

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI (sync SQLAlchemy — see plan D-1) |
| Database | PostgreSQL 16 + Alembic |
| Background jobs | Celery + Redis, DB-backed job tracking |
| Auth | JWT access tokens + rotating refresh cookies, scrypt KDF |
| Money | Integer minor units — never floats |
| Tests | pytest + Testcontainers (real Postgres), seeded-PRNG property tests |
| Observability | Prometheus `/metrics`, request IDs, append-only event history |
| Frontend | React/TS (Phase 8 — backend is built first) |

## Quickstart

```bash
docker compose up -d db redis    # infra
docker compose up migrate api worker   # schema + services
# or just: docker compose up --build
```

API is at http://localhost:8000 — interactive docs at `/docs`.

### Local development (without Docker for the app)

```bash
cd backend
python -m venv .venv && source .venv/Scripts/activate   # or .venv/bin on *nix
pip install -e ".[dev]"
cp ../.env.example ../.env
docker compose up -d db redis
alembic upgrade head
uvicorn app.main:app --reload
pytest
```

### Bootstrap an organization

`POST /api/v1/organizations` is the provisioning endpoint (creates org +
first admin). It is intentionally open for the demo; gate it for real
deployments.

```bash
curl -X POST localhost:8000/api/v1/organizations \
  -H 'Content-Type: application/json' \
  -d '{"name":"Acme Markets","admin_email":"admin@acme.test","admin_password":"s3cure-passphrase"}'

curl -X POST localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@acme.test","password":"s3cure-passphrase"}'
```

## Repository layout

```
backend/
  app/
    core/            # config, database, security, error envelope, counters
    shared/          # money (minor units), currencies, pagination
    modules/         # auth, organizations, users, audit, providers, imports,
                     #  transactions, reconciliation(+engine), exceptions,
                     #  settlements, periods, reporting
    workers/         # Celery app, jobs table, task definitions
    tests/
  alembic/           # schema migrations
benchmarks/          # k6 load-test harness
docs/                # product spec + implementation plan
docker-compose.yml
```

## Design highlights

- **Deterministic engine** — sorted iteration, injected clock, integer math,
  rule versions pinned per run; identical inputs always produce identical
  outcomes (property-tested).
- **Idempotency everywhere** — file-hash dedupe, atomic job claiming
  (`UPDATE … WHERE status='pending'`), DB uniqueness constraints as the final
  backstop against retries and duplicate task delivery.
- **Explainability** — every match persists structured evidence
  (rule, per-field expected/observed checks, rule version).
- **Append-only history** — audit log, exception events, period events;
  status changes never erase history.
- **Org isolation** — every tenant-owned row carries `organization_id`, scoped
  at the service layer and covered by dedicated cross-tenant tests.

## Testing

```bash
cd backend
pytest                      # unit + integration (testcontainers spins up Postgres)
TEST_DATABASE_URL=postgresql+psycopg://... pytest   # against an existing DB
ruff check . && mypy app
```
