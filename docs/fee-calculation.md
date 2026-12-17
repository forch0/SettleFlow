# Fee Calculation

Providers routinely deduct fees before settling. Without fee rules, every
correctly-settled transaction looks like an amount mismatch — the
engine's most important financial feature is telling *explained* gaps
from real ones.

## Configuration

Fee rules live on `provider_rule_versions.fee_configuration` and are
snapshotted onto each reconciliation run (versioned — config changes
never retroact).

```json
{
  "type": "fixed" | "percentage" | "fixed_plus_percentage",
  "fixed_amount_minor": 50000,
  "percentage_bps": 200,
  "min_fee_minor": null,
  "max_fee_minor": null,
  "applicable_statuses": ["successful"]
}
```

| Field | Meaning |
|---|---|
| `fixed_amount_minor` | Flat fee in minor units (kobo/cents) |
| `percentage_bps` | Basis points — 200 = 2.00% |
| `min_fee_minor` / `max_fee_minor` | Optional floor / cap |
| `applicable_statuses` | Optional status filter; empty = all |

`parse_fee_config` validates defensively — a malformed config disables
fee evaluation for that run rather than guessing.

## Expected-fee math

```
fee = fixed_component + round(gross × bps / 10_000)
fee = clamp(fee, min_fee_minor, max_fee_minor)
expected_net = gross − fee
```

- Percentage rounding uses `Decimal` with banker's rounding
  (`ROUND_HALF_EVEN`) — the settlement-industry convention. Half-kobo
  ties don't accumulate bias.
- All arithmetic is integer minor units end to end; the `Decimal` is
  used only for the percentage step, then quantized immediately.

## How matching uses it

When stage-2 amount verification fails and a fee rule applies to the
internal transaction's status:

1. `expected_net = gross − expected_fee` is computed.
2. If `provider_amount == expected_net` → **`fee_adjusted_match`**. A
   settlement leg is persisted with the engine-computed breakdown
   (gross, fee, net).
3. Else, if the provider file *itself* reports a fee or net that
   contradicts the rule → **`fee_discrepancy`** — "we disagree about the
   fee," not "money is missing."
4. Otherwise → plain `amount_mismatch`.

The spec's canonical case: ₦25,000 gross, ₦500 fixed fee, provider
settles ₦24,500 → `fee_adjusted_match`, leg `{gross: 2_500_000,
fee: 50_000, settled: 2_450_000}`.

## Settlement legs vs. state

`fee_adjusted_match` and `exact_match` legs are persisted to
`transaction_settlements`. `transactions.settlement_state` is then
*derived*: sum distinct provider legs (deduped across reruns) vs. the
fee-adjusted expected amount → `settled` / `partially_settled` /
`over_settled`. Nothing ever writes the state directly — it is always a
consequence of evidence.

## Design notes

- The engine never mutates source amounts. It computes *expectations*
  and compares — a provider's reported values stay intact for evidence.
- `applicable_statuses` exists because some providers only fee
  successful transactions (refunds settle gross).
- Fee rules come from the run's snapshot, not live config: reconciling
  last month's file uses last month's fee rule.
