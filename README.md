# SettleFlow

**A financial reconciliation & settlement operations engine — built to be
read, run, and trusted.**

SettleFlow is a production-oriented system that automates the hardest part
of payment operations: proving that every internal transaction was settled
correctly by an external provider. It ingests both sides of the ledger,
matches them through a deterministic seven-stage engine, explains every
decision with structured evidence, and gives operations teams a governed
workflow for the exceptions that remain.

> Every financial record is accounted for. Every reconciliation decision is
> explainable. Every resolution is traceable.

**Verified end-to-end:** 121 tests green · ruff + mypy clean · 8 migrations ·
live-verified twice — a scripted demo runs real data through the running
API and diffs outcomes against an expected-results fixture (46 matches /
7 exceptions, exact).

---

## The problem

A payment company records thousands of sales internally, then receives a
settlement file from its provider (bank, PSP, aggregator). The two sides
never line up perfectly: fees are deducted, settlements arrive in bulk,
references get mangled, some sales never settle at all. Today this gets
reconciled in spreadsheets — unverifiable, unrepeatable, and unauditable.

SettleFlow replaces the spreadsheet with an engine: files in, typed and
evidenced outcomes out — and a governed workflow for everything that
needs a human.

## What it does — the whole job in one loop

| Step | What happens |
|---|---|
| **Configure** | Each provider gets versioned rules: column mapping, reference aliases (e.g. strip `PL-` prefixes), fee rules from the contract |
| **Import** | CSV/XLSX streamed through validation, hash-dedupe, and row-level error capture into canonical transactions — one atomic commit per file |
| **Reconcile** | A pure deterministic engine matches records through seven stages |
| **Explain** | Every match persists a `checks[]` evidence table — expected vs observed, per field, with the rule version that produced it |
| **Triage** | Whatever doesn't match becomes a typed, prioritized exception with a full lifecycle: assignment, notes, transitions, governed resolution |
| **Close** | Reconciliation periods seal with checks (runs terminal, exceptions cleared — or explicitly accepted on record) and a frozen summary snapshot |

## The engine — why it's trustworthy

`backend/app/modules/reconciliation/engine/` is a **pure function**:
frozen `EngineRecord`s in → `MatchDecision`s + `ExceptionDraft`s out.
No database, no clock, no globals — so it can be property-tested and
replayed exactly.

**Stage order** (cheapest certainty first, human judgment last):

```
duplicates → reference match → alias match → 1:N groups → N:1 groups
           → fallback candidates → classification
```

**Determinism contract:** sorted iteration at every decision point ·
injected `run_at` clock · integer minor-unit arithmetic only · provider
rule versions snapshotted onto each run. Identical inputs → identical
outcomes, always (property-tested with shuffled inputs).

**Outcomes:**

| Outcome | Meaning |
|---|---|
| `exact_match` | Reference + financial verification passed |
| `alias_match` | Reference matched via a declared alias rule |
| `fee_adjusted_match` | Gap fully explained by the provider's fee rule |
| `group_match` | Settlement leg of a 1:N or N:1 group (bounded subset-sum) |
| `potential_match` | Same amount + day + currency — nominated for human review, never auto-accepted |
| `mismatch` | Related by reference but financially divergent → match + typed exception |

**Exceptions raised:** `missing_settlement`, `awaiting_settlement`
(inside grace window), `amount_mismatch`, `fee_discrepancy`,
`currency_mismatch`, `status_mismatch`, `duplicate_*`,
`unknown_provider_transaction` — each with severity + evidence.

**Fee rules** support fixed / percentage(bps) / fixed+percentage with
floors, caps, and banker's rounding — so a ₦25,000 sale settling at
₦24,950 under a ₦50-flat rule is *explained*, not flagged. A gap that
contradicts the fee rule becomes `fee_discrepancy`, not a generic mismatch.

## Reliability by construction

- **Idempotent everywhere** — file-hash dedupe on imports, idempotency-key
  replay on run creation, atomic job claiming (`UPDATE … WHERE status`),
  DB unique constraints as the final backstop.
- **Reruns are safe** — a rerun mints a new run over the same imports;
  the original stays frozen. Settlement legs are unique per match, so
  re-evidenced pairs don't double-count.
- **Append-only history** — audit log, exception events, period events,
  notes: sequenced by identity columns, never mutated.
- **Multi-tenant by construction** — every tenant row carries
  `organization_id`, enforced at the service layer; cross-org reads are
  404s, covered by dedicated tests.
- **Crash-safe imports** — parse + dedupe + job completion commit in one
  transaction; job bookkeeping uses a separate session.
- **Auth** — short-lived JWT access tokens + rotating refresh cookies;
  four RBAC roles; deactivated users locked out instantly.

## Feature surface

- **Ingestion**: CSV + XLSX streaming, canonical transactions, duplicate
  detection (in-file + cross-file), row-level error capture with original
  payloads, content-hash dedupe
- **Matching**: seven-stage pipeline, fee-aware verification, alias rules,
  1:N + N:1 group matching (node-budgeted; oversized groups degrade to
  human review), fallback candidates, grace-window classification
- **Settlement tracking**: per-match settlement legs + derived
  `settlement_state` per transaction (settled / partially_settled /
  over_settled / delayed), accumulated across runs and imports
- **Exceptions**: state machine (open → investigating → resolved /
  accepted / escalated), assignment, notes, resolutions with category +
  explanation, append-only event history, keyboard-first triage UI
- **Periods**: named windows with governed close — seal only when clean
  or accept outstanding with a recorded reason; reopen requires
  authorization; frozen summary snapshots
- **Security**: org isolation, RBAC, org/user management, rotating
  sessions, complete audit log
- **Observability**: Prometheus `/metrics`, health + readiness probes,
  request IDs, OpenAPI spec for the whole surface (Swagger + ReDoc)
- **Reports**: overview rollup, exception + run aggregates, settlement
  state distribution — all org-scoped

## The frontend

A React 19 + TypeScript ops console with a public marketing site —
the visual system encodes the product: internal cyan meets provider
violet and settles into mint.

- **Public**: landing page with a lazy-loaded WebGL convergence hero,
  numbered chapters (stepper, bento, rail timeline, terminal-evidence
  card, scenario dossiers), split-screen login, and a **`/demo` page that
  provisions a real org and runs the actual pipeline live**
- **Portal**: dashboard · providers + rule-version editor with live fee
  preview · imports with a 3-step upload wizard and row forensics ·
  runs + **Match Explorer** (two lanes, outcome-colored edges, evidence
  drawer) · exception queue + keyboard-first triage workspace · periods
  with close checklist · reports · team · audit log · settings
- Dark + light themes, reduced-motion support, skeleton loading, command
  palette, in-memory token + silent refresh

## Architecture

```
┌────────────┐   CSV/XLSX    ┌─────────────────────────────────────┐
│  internal  │ ────────────▶ │  imports → canonical transactions   │
│  provider  │ ────────────▶ │  (dedupe, validate, atomic commit)  │
└────────────┘               └───────────────┬─────────────────────┘
                                             ▼
                                   ┌───────────────────┐
                                   │  pure engine      │  EngineRecords in
                                   │  (7 stages)       │  decisions + drafts out
                                   └─────────┬─────────┘
                                             ▼
                          matches + settlement legs + exceptions
                                             ▼
                    ┌────────────────┬──────────────┬───────────────┐
                    │ exception flow │ period close │ reports/audit │
                    └────────────────┴──────────────┴───────────────┘
```

- **Modules** (`backend/app/modules/`): auth, organizations, users,
  audit, providers, imports, transactions, reconciliation (+engine),
  exceptions, settlements, periods, reporting — each with models /
  schemas / service / router
- **Jobs**: Celery + Redis in production, DB-backed job tracking with
  atomic claiming; `SETTLEFLOW_DISPATCH_MODE=inline` runs jobs
  synchronously for demos without Redis
- **Key invariants**: money is always integer `*_minor` + `currency` —
  never floats · human refs (`IMP-`, `RUN-`, `EXC-`, `PER-`) via a
  counter table · history ordered by `seq` identity, not timestamps ·
  engine stage order is fixed and documented
- **Schema**: 8 Alembic migrations; org-scoped uniqueness for record
  identity (`normalized_reference` + org + source + provider)

## API surface — `/api/v1` (44 endpoints, OpenAPI-documented)

| Group | Endpoints |
|---|---|
| `auth` | login · refresh · logout · me |
| `organizations` | provision org + first admin |
| `users` | list · invite · activate/deactivate (RBAC roles) |
| `providers` | CRUD + versioned rule configurations |
| `imports` | internal/provider upload · list · detail · records · row errors |
| `reconciliation` | create run (idempotent) · list/get · matches · exceptions · summary · retry · rerun |
| `exceptions` | queue (filtered, paged) · detail · transition · notes · assign · resolve · events |
| `periods` | list/create · close (with outstanding-accept) · reopen · events |
| `reports` | org overview rollup · aggregates |
| `meta` | health · readiness · Prometheus metrics |
| `audit` | org audit log |

Interactive docs at **`/docs`** and **`/redoc`** when the API is running.

## Quickstart

```bash
# infra (Postgres 16 + Redis)
docker compose up -d db redis

# backend
cd backend
python -m venv .venv && .venv/Scripts/activate    # .venv/bin on *nix
pip install -e ".[dev]"
cp ../.env.example ../.env
alembic upgrade head
SETTLEFLOW_DISPATCH_MODE=inline uvicorn app.main:app --reload

# frontend (separate terminal)
cd frontend
npm install
npm run dev        # http://localhost:5173 → proxies /api → :8000
```

**Fastest path to "wow":** open http://localhost:5173/demo — one click
provisions an org, installs provider rules, imports the checked-in
sample dataset (one of every engineered case), runs the engine, and
renders the Match Explorer against verified outcomes.

**Headless demo:**
```bash
python backend/scripts/generate_sample_data.py   # writes sample-data/
python backend/scripts/demo.py                   # live-run vs expected.json
```

**Tests:**
```bash
cd backend
pytest                        # 121 tests — unit + integration (real Postgres)
TEST_DATABASE_URL=postgresql+psycopg://... pytest   # against existing DB
ruff check . && mypy app
```

## How a company plugs in

API-first. One-time setup (`POST /organizations`, `/providers`,
`/providers/{id}/versions`), then the daily loop is three calls —
upload internal file, upload provider file, create a run — all
idempotent. Exceptions feed ops via the console or `GET /exceptions`
into their own tooling; period close seals a frozen summary;
`/openapi.json` generates client SDKs. Files are the transport —
direct PSP connectors, scheduled runs, and outbound webhooks are the
documented "where next".

## Repository layout

```
backend/
  app/
    core/            # config, database, security, error envelope, counters
    shared/          # money (minor units), currencies, pagination
    modules/         # auth, orgs, users, audit, providers, imports,
                     #  transactions, reconciliation(+engine), exceptions,
                     #  settlements, periods, reporting
    workers/         # Celery app, jobs table, tasks
    tests/           # 121 tests — unit, integration, property, failure-matrix
  alembic/           # 8 schema migrations
  scripts/           # sample-data generator, demo driver, smoke test
frontend/
  src/lib/           # API client (silent refresh), hooks, types, formatters
  src/components/    # ui primitives, domain bits, shell, webgl hero
  src/routes/        # public (landing/login/demo) + /app/* portal
benchmarks/          # k6 load-test harness (3 dataset sizes)
sample-data/         # deterministic demo dataset + expected.json
docs/                # spec, implementation plan, 13 design docs, ui-guide
```

## Design decisions worth noting

- **Sync SQLAlchemy + threadpool** over async — simpler, and the engine
  is CPU-bound pure code anyway (documented as plan D-1)
- **`scrypt` KDF** — stdlib password hashing; no compiled-wheel
  dependency issues
- **`seq` identity columns** for history ordering — rows in one
  transaction share a `created_at`
- **Savepoint-mode test sessions** — production rollback paths are
  exercised without destroying fixture rows
- **Expected-results fixture** — `demo.py` diffs live outcomes against
  `expected.json`; it already caught a real field-name drift where fee
  rules and aliases were silently dropped on the API path

## Where next

Honest gaps for true hands-off production: scheduled/auto runs, direct
PSP connectors (files only today), outbound webhooks (consumers poll),
CSV/accounting export endpoints, real k6 measurements for
`docs/performance-results.md`.

---

**Stack:** Python 3.12 · FastAPI · PostgreSQL 16 · SQLAlchemy + Alembic ·
Celery + Redis · pytest + Testcontainers · React 19 · TypeScript · Vite ·
TanStack Router/Query · Tailwind v4 · GSAP · react-three-fiber
