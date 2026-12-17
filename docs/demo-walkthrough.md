# Demo Walkthrough

A scripted end-to-end narrative showing every engine outcome against a
running API, verified automatically against a checked-in fixture. Total
time: ~2 minutes.

## 0. Setup

```bash
# Postgres reachable via DATABASE_URL (see README). For a local demo
# without Redis, run jobs in-request:
export SETTLEFLOW_DISPATCH_MODE=inline
cd backend && .venv/Scripts/python -m uvicorn app.main:app --port 8000
```

## 1. Generate the dataset

```bash
python backend/scripts/generate_sample_data.py --out sample-data
# -> sample-data/{internal.csv, provider.csv, expected.json}
```

The generator is deterministic. Alongside 40 clean pairs it bakes in one
of each interesting case:

| Baked-in case | Rows | Expected outcome |
|---|---|---|
| Fee deduction | `TXN-FEE-001` ₦25,000 → settled ₦24,950 | `fee_adjusted_match` |
| Amount gap | `TXN-MISM-001` $1,500.50 vs $1,600 | `mismatch` + `amount_mismatch` |
| 1:N settlement | `TXN-GRP-001` = legs ₦25,000 + ₦14,950 | `group_match` |
| N:1 bulk settle | `TXN-GRP-A`+`B` = one ₦14,900 settlement | `group_match` |
| Reference alias | `PL-TXN-ALIAS-001` (provider prefixes refs) | `exact_match` via `ALIAS:strip_pl` |
| No settlement | `TXN-MISS-001` | `missing_settlement` |
| Provider orphan | `PRV-ORPHAN`, `PRV-DUP` (first row) | `unknown_provider_transaction` ×2 |
| Duplicates | `TXN-GRP-001` row 2, `PRV-DUP` row 2 | `duplicate_*` exceptions |
| Failed txn | `TXN-FAIL-001` | nothing — no settlement expected |
| Fuzzy pair | `TXN-FB-001` vs `SET-UNREL` (same amount/day) | `potential_match` |

`expected.json` declares all of it — plus the fee rule
(`{fixed: ₦50}`) and alias rule (`strip_prefix PL-`) the demo must
configure for the outcomes to be true.

## 2. Run the demo driver

```bash
python backend/scripts/demo.py --data sample-data
```

The script provisions a fresh org and walks the real API surface:

1. `POST /organizations` + `POST /auth/login`
2. `POST /providers` + `POST /providers/{id}/versions` — installs the
   column mapping, the `reference_aliases` rule, and the fee rule from
   `expected.json`
3. `POST /imports/internal` + `POST /imports/provider` — streams both
   CSVs through the real pipeline (parse → dedupe → canonical
   transactions) in one request under `inline` dispatch
4. `POST /reconciliation-runs` → job executes → `GET` run detail
5. **Verification**: fetches `/runs/{id}/matches` and
   `/runs/{id}/exceptions`, then diffs outcome/type counts against
   `expected.json` — a green run means every engineered case produced
   exactly its declared outcome
6. Asserts `strip_pl` appears in match evidence (proves the alias rule
   fired, not a coincidental match)

Expected output tail:

```
[11] PASS match outcomes — actual={...} expected={...}
[12] PASS exception types — ...
[13] PASS alias rule evidence
[14] PASS run summary — ...
All 14 demo checks passed — outcomes match expected.json
```

## 3. Inspect the evidence

Everything the demo prints is also browsable:

- `GET /api/v1/reconciliation-runs/{id}/matches` — every match carries a
  `checks[]` array showing expected vs observed per field, the rule that
  produced it, and the stage
- `GET /api/v1/reconciliation-runs/{id}/exceptions` — typed, prioritized
- `GET /api/v1/reconciliation-runs/{id}/summary` — rollup counts
- `POST /api/v1/reconciliation-runs/{id}/rerun` — mints a new run over
  the same imports; results are reproducible (deterministic engine)

## Why this exists

`smoke.py` proves the API surface works; `demo.py` proves the engine is
*correct* — sample data, declared expectations, and an automated diff.
It doubles as a regression suite: the fixture caught a real integration
bug during development (schema/engine field-name drift that silently
disabled fee and alias rules), which is now also covered by
`TestRuleConfigurationPropagation` in `tests/test_reconciliation.py`.
