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

Design docs in `docs/`: [product-overview](docs/product-overview.md) ·
[architecture](docs/architecture.md) ·
[database-design](docs/database-design.md) ·
[reconciliation-engine](docs/reconciliation-engine.md) ·
[matching-rules](docs/matching-rules.md) ·
[fee-calculation](docs/fee-calculation.md) ·
[import-pipeline](docs/import-pipeline.md) ·
[exception-lifecycle](docs/exception-lifecycle.md) ·
[reliability](docs/reliability.md) ·
[security](docs/security.md) ·
[testing-strategy](docs/testing-strategy.md) ·
[performance-results](docs/performance-results.md) ·
[demo-walkthrough](docs/demo-walkthrough.md) ·
[ui-plan](docs/ui-plan.md) ·
[ui-guide](docs/ui-guide.md) — reusable design system for other projects

**Try it**: `python backend/scripts/generate_sample_data.py` then
`python backend/scripts/demo.py` against a running API — see
[demo-walkthrough](docs/demo-walkthrough.md). Or run the frontend and hit
`/demo` — one click provisions an org, imports the sample dataset, and
renders the match explorer against real outcomes.

**Status**: 121 tests green · ruff + mypy clean · 8 migrations ·
live-verified via `smoke.py` + `demo.py` (46 matches / 7 exceptions
matching `expected.json` exactly).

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
| Frontend | React 19 + Vite + TS — TanStack Router/Query, Tailwind v4, GSAP, react-three-fiber |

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
SETTLEFLOW_DISPATCH_MODE=inline uvicorn app.main:app --reload
pytest
```

`inline` dispatch runs jobs synchronously in-request — handy for demos
without a Redis/worker. Tests use `disabled` and invoke processing
functions directly.

### Frontend

```bash
cd frontend
npm install
npm run dev     # http://localhost:5173 — proxies /api → :8000
```

`/demo` runs the full pipeline against the live API; `/login` → `/app`
is the ops console. Build/typecheck: `npm run build` (or `npx tsc -b`).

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
  scripts/           # sample-data generator, demo driver
frontend/            # React 19 + Vite + TS — see docs/ui-plan.md
  src/lib/           # api client (in-memory token + silent refresh), hooks
  src/components/    # ui primitives, domain bits, shell, webgl hero
  src/routes/        # public (landing/login/demo) + /app/* portal
benchmarks/          # k6 load-test harness
docs/                # product spec, implementation plan, design docs
sample-data/         # generated demo dataset + expected results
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
- **Convergence design system** — the UI encodes the product: internal cyan,
  provider violet, agreement mint; money in JetBrains Mono tabular; a WebGL
  convergence hero; a lanes-and-edges Match Explorer with a per-match
  evidence drawer.

## How a company plugs in

API-first: provision an org, declare provider rule versions (mapping +
aliases + fee rules), then the daily loop is three calls — upload both
files, create a run, read exceptions. Ops triage happens in the console
or via API; period close seals a frozen summary; `/openapi.json` gives
client SDKs for free. Files are the transport — direct PSP connectors,
scheduled runs, and outbound webhooks are the documented "where next".

## Testing

```bash
cd backend
pytest                      # unit + integration (testcontainers spins up Postgres)
TEST_DATABASE_URL=postgresql+psycopg://... pytest   # against an existing DB
ruff check . && mypy app
```
