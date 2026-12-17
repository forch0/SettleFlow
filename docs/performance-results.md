# Performance Results

> **Status**: benchmark harness shipped (`benchmarks/reconciliation.k6.js`);
> fill this page with measured numbers after a k6 run against a target
> deployment.

## Harness

`benchmarks/reconciliation.k6.js` exercises the real flow at the spec's
three dataset sizes:

| `DATASET` | Transactions per side |
|---|---|
| `small` | 1,000 |
| `medium` | 10,000 |
| `large` | 100,000 |

```bash
k6 run -e BASE_URL=http://localhost:8000 \
       -e ADMIN_EMAIL=admin@acme.dev -e ADMIN_PASSWORD=... \
       -e DATASET=medium benchmarks/reconciliation.k6.js
```

Two scenarios run concurrently: a full pipeline pass (upload → run →
results) timed via `sf_run_duration`, and 20-VU read load on the hot
endpoints (runs list, exception queue, reports) timed via
`sf_poll_latency`.

## Thresholds under test

- Read endpoints: **p95 < 500 ms** at 20 concurrent readers.
- Error rate: **< 1%** under load.

## Where the cost actually is (design notes)

Expected bottlenecks, by construction:

- **Import parsing** — O(rows) streaming + batched inserts; the
  dominant per-file cost. `_RowSink` batches flushes rather than
  row-at-a-time commits.
- **Stage-1 matching** — O(n) hash probe on `normalized_reference` with
  identity indexes backing the queries.
- **Group matching** — intentionally bounded: `max_group_candidates` +
  `SUBSET_NODE_BUDGET` + `max_group_size` cap the subset-sum; oversized
  groups degrade to `potential_match` rather than exponential search.
  Worst case is *declined work*, not unbounded work.
- **Settlement-state derivation** — one grouped query per internal
  transaction in the run; O(records), index-backed.
- **Reports** — grouped `COUNT`/`SUM` over org-scoped rows; the listed
  indexes (`ix_exceptions_org_status`, `ix_settlements_org`,
  `ix_periods_org_status`) are the deliberate read paths.

## Template for results

| Dataset | Import (s) | Run (s) | Reads p95 | Errors |
|---|---|---|---|---|
| small | — | — | — | — |
| medium | — | — | — | — |
| large | — | — | — | — |

Environment used for measurement (CPU, RAM, Postgres location, dispatch
mode): *record here*.
