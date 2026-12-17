# Matching Rules & Evidence

How the engine decides, and how every decision is recorded so a human
can verify it without reading source code.

## Normalization

External references are normalized before comparison
(`app/shared/normalization.py`): trimmed, case-folded, whitespace- and
separator-collapsed. The result is stored as `normalized_reference` and
is the identity key — dedupe and stage-1 probing key on it, never on the
raw value.

## Outcomes

| Outcome | Meaning |
|---|---|
| `exact_match` | Reference + all financial checks agree |
| `fee_adjusted_match` | Reduced settlement equals expected net of the configured fee |
| `group_match` | Bounded subset-sum over a shared grouping key (1:N or N:1) |
| `potential_match` | Fallback/candidate overflow — for human review, never auto-accepted |
| `mismatch` | Related by reference, but a decisive financial check failed |

`mismatch` still creates a match row: the records *are* related, the
relationship is just broken — it carries the exception alongside.

## Evidence shape

Every match persists:

```json
{
  "rule": "REFERENCE_AMOUNT_CURRENCY",
  "outcome": "exact_match",
  "checks": [
    {"field": "reference", "expected": "TXN-001", "observed": "TXN-001", "passed": true},
    {"field": "amount_minor", "expected": 2500000, "observed": 2500000, "passed": true},
    {"field": "currency", "expected": "NGN", "observed": "NGN", "passed": true},
    {"field": "transaction_status", "expected": "successful", "observed": "successful", "passed": true},
    {"field": "transaction_date", "expected": "…", "observed": "…", "passed": true}
  ],
  "rule_version": "3",
  "normalization_version": "1.0",
  "stage": 1
}
```

Answering the spec's explainability checklist: which records (match
items), which rule (`rule` + `matching_rule` column), which fields
agreed/diverged (`checks`), fee rule involvement (`outcome` +
`expected_fee_minor` check), fallback involvement (`fallback: true`,
`stage: 6`), rule version (`rule_version`).

## Rules in order of trust

| Rule | Trigger | Notes |
|---|---|---|
| `REFERENCE_AMOUNT_CURRENCY` | Normalized refs equal | Stages 1–2; the strict default |
| `ALIAS:{rule_id}` | Configured transform makes refs equal | `strip_prefix`/`strip_suffix`/`identity`; exact rule id in evidence |
| `GROUP` | Subset-sum over shared batch ref or same-day+currency | Bounded; degrades to `potential_match` |
| `FALLBACK_AMOUNT_CURRENCY_WINDOW` | Amount + currency + ±N days, no ref match | Always `potential_match` |

## Verification precedence

When multiple checks fail, precedence determines the exception type:
**currency → amount → status**. Rationale: a currency disagreement means
you are probably comparing the wrong things entirely; status is the
weakest signal (provider status vocabularies drift).

`transaction_date` never disqualifies — settlement lag is normal — but
it is recorded for human review.

## Alias rules

Configured per provider in `mapping_configuration.reference_aliases`:

```json
{"reference_aliases": [
  {"id": "strip_pl", "field": "provider_reference",
   "transform": "strip_prefix", "argument": "PL-"}
]}
```

`PL-TXN-001` matches internal `TXN-001` via `ALIAS:strip_pl` — the exact
rule id is in the evidence, so config changes can't silently alter
interpretation.

## Duplicates

`is_duplicate` records never enter candidate pools — they become
`duplicate_internal_record`/`duplicate_provider_record` exceptions naming
the original. The first-seen record stays fully matchable: dedupe is
identity analysis, not deletion.

## Exception typing

| Type | Raised when |
|---|---|
| `amount_mismatch` | Related pair, amount gap unexplained |
| `currency_mismatch` | Related pair, currencies differ |
| `status_mismatch` | Related pair, statuses disagree |
| `fee_discrepancy` | Provider's own fee breakdown contradicts the rule |
| `missing_settlement` | Successful internal, past grace, no settlement |
| `awaiting_settlement` | Successful internal, inside grace window |
| `unknown_provider_transaction` | Provider record matches nothing |
| `duplicate_*_record` | Repeat of an already-seen identity |
| `potential_match` | Fallback nomination or oversized group |
| `partial_settlement`, `delayed_settlement` | Settlement-derived states |
