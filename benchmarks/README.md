# Benchmarks

`reconciliation.k6.js` exercises the hot paths at the spec's three dataset
sizes (1k / 10k / 100k transactions): auth, import upload, run polling,
exception queue, and the reporting rollups.

```bash
k6 run -e BASE_URL=http://localhost:8000 \
       -e ADMIN_EMAIL=admin@acme.dev -e ADMIN_PASSWORD=... \
       -e DATASET=medium benchmarks/reconciliation.k6.js
```

Thresholds encode the targets: read endpoints p95 < 500 ms under 20 VUs,
error rate < 1%. Run timing is measured separately via
`sf_run_duration` — the engine's cost is per-file batch, dominated by
import parsing and bulk inserts rather than the matching stages.
