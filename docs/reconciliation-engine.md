# Reconciliation Engine

The engine is the heart of SettleFlow and deliberately the simplest code
in the system: a **pure function**. It lives in
`app/modules/reconciliation/engine/` and never imports the ORM, reads the
clock, or touches global state.

## Interface

```python
run_matching(
    internal_records: list[EngineRecord],
    provider_records: list[EngineRecord],
    ctx: EngineContext,
) -> EngineResult
```

- `EngineRecord` — a frozen dataclass: canonical fields only (normalized
  reference, integer minor amounts, status, dates, duplicate flags).
- `EngineContext` — everything the run depends on, injected: `run_at`
  (the *only* "now"), alias rules, fee config, grace window, group
  bounds, rule version.
- `EngineResult` — `MatchDecision`s, `ExceptionDraft`s, and the
  consumed/unmatched id pools. Persistence happens outside.

## The determinism contract

- Every candidate set iterates in a fixed sorted order
  `(normalized_reference, transaction_date, id)` — dict/set iteration
  order can never influence outcomes.
- No wall-clock reads; `ctx.run_at` is the only "now".
- Integer minor units only; no floats anywhere.
- Rule configuration arrives inside `ctx`, snapshotted at run creation.

Verified by property tests: shuffled inputs produce byte-identical
decisions across seeds (`test_engine_properties.py`).

## Stage pipeline

Stages compose as functions over unmatched pools; consumed records leave
the pool. Order matters — earlier stages are the most trusted.

```
stage 0  identity split   flagged duplicates → DUPLICATE_* exceptions
stage 1  reference match  normalized_reference equality
stage 2  financial verify currency → amount → status precedence
stage 3  alias rules      configured reference transforms, rule id logged
stage 4  1:N groups       one internal ↔ many provider legs (bounded)
stage 5  N:1 groups       many internal ↔ one settlement (bounded)
stage 6  fallback         amount+currency+window → POTENTIAL_MATCH only
        classify         leftovers → typed exceptions
```

**Stage 2 precedence**: currency beats amount beats status — the first
decisive failure names the exception type. Dates are evidence-only:
settlements legitimately post days after transaction date.

**Related-but-divergent pairs** (e.g. same reference, different amount)
produce a `mismatch` match *and* a typed exception — the records are
consumed as related, not orphaned.

**Group matching** (stages 4–5) requires a shared grouping key —
`settlement_batch_reference` when present, else same-day + currency —
then a node-budgeted DFS subset-sum (`SUBSET_NODE_BUDGET`,
`max_group_size`, `max_group_candidates`). Oversized candidate sets
degrade to `POTENTIAL_MATCH` for humans instead of combinatorial search.

**Fallback** (stage 6) never auto-accepts: it only nominates a
`POTENTIAL_MATCH` candidate for review and consumes both records out of
"lost" classification.

## Classification (unmatched leftovers)

- Successful internal records → `awaiting_settlement` (within grace
  window, low severity) or `missing_settlement` (past it, high).
- Failed internals → nothing (no settlement expected).
- Provider orphans → `unknown_provider_transaction`.

## Fee integration

When a `FeeConfig` is pinned and the amount check fails, the engine asks
"does the gap equal the expected fee?":

- observed == gross − expected_fee → `fee_adjusted_match` (+ settlement
  leg with the computed breakdown)
- provider reported its own fee/net that contradicts the rule →
  `fee_discrepancy`
- otherwise → plain `amount_mismatch`

See `fee-calculation.md` for rule semantics.

## Outputs that persist

| Engine output | Table |
|---|---|
| `MatchDecision` | `reconciliation_matches` + `match_items` |
| `MatchDecision.settlement_legs` | `transaction_settlements` |
| `ExceptionDraft` | `reconciliation_exceptions` (identity-deduped) |
| — (derived) | `transactions.settlement_state` from summed legs |

## Versioning

`NORMALIZATION_VERSION` + `ENGINE_VERSION` + the provider's
`matching_rules_version` are stamped on every run and into every evidence
blob. Bumping a version changes future runs; past runs replay under
their pinned snapshot.
