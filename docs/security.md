# Security

## Authentication

- **Access token**: short-lived JWT (HS256, `sub` = user id) in the
  `Authorization: Bearer` header.
- **Refresh token**: opaque, rotating, stored in an `httpOnly` cookie
  (not readable by JS, not in URLs/logs). Each refresh rotates the
  token and links it in a family — **presenting a rotated-out token
  revokes the whole family** (theft detection).
- **Passwords**: `hashlib.scrypt` (memory-hard KDF). stdlib-only — no
  external hashing dependency. On Linux deployments argon2id could be
  swapped in trivially; scrypt is the honest portable default.
- `logout` revokes the presented refresh token.

## Authorization (RBAC)

Roles live on `users.role` and are read **from the database per request**
— never from the token — so deactivation and demotion take effect
immediately.

| Role | Can do |
|---|---|
| `administrator` | Everything: users, providers, imports, runs, triage, govern periods |
| `finance_manager` | Operations + period close/reopen (the governed actions) |
| `analyst` | Imports, runs, exception triage — not period governance |
| `auditor` | Read-only everywhere — sees everything, changes nothing |

`require_roles(...)` dependencies enforce this declaratively on the
router; writes and governance are separate dependency tiers
(`WriterDep` vs `GovernDep`).

## Tenant isolation

- Every tenant-owned row carries `organization_id`; every service takes
  it explicitly and scopes every query.
- Cross-organization access returns **404**, not 403 — existence of the
  resource is itself not disclosed.
- Dedicated tests (`test_org_isolation.py`, cross-org checks in every
  suite) verify invisibility in both directions.

## Audit trail

`audit_logs` is append-only: actor, action, resource, details,
timestamp. Every mutating endpoint records an entry — provisioning,
logins, uploads, run creation/retry/rerun, transitions, assignments,
resolutions, period events. The log is itself a first-class read API
(`/audit-logs`), auditor-accessible.

## Web defenses

- Consistent error envelope — internal details never leak; unexpected
  errors are logged with the request id and return a generic
  `INTERNAL_ERROR`.
- Upload constraints: extension allowlist, size limits, per-row
  validation — files can't smuggle in arbitrary types or oversized
  payloads.
- No raw SQL string interpolation anywhere — SQLAlchemy parameterization
  throughout.
- Secrets via environment (`SETTLEFLOW_*`), never in code or logs;
  `.env.example` documents names only.

## Hardening notes for production

- `POST /organizations` is intentionally open for the demo — gate it
  (invite flow or admin-only) in real deployments.
- Add rate limiting on `/auth/login` (e.g. slowapi) — the API is
  stateless so per-IP limiting fits.
- The dev JWT secret must be ≥32 bytes and come from secrets
  management; the committed default exists only for local runs.
- HTTPS-only cookies (`secure=True`) at the edge behind TLS.
