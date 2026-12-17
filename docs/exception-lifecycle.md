# Exception Lifecycle

An exception is a persistent operational record — the unit of work an
analyst owns. It is created by a reconciliation run, triaged by people,
and closed with a documented resolution.

## State machine

```
OPEN ──► INVESTIGATING ──┬──► RESOLVED     (terminal)
                         ├──► ACCEPTED     (terminal)
                         └──► ESCALATED ──► INVESTIGATING
```

Implemented as an explicit transition table in
`app/modules/exceptions/service.py` — the state machine is data, not
scattered `if`s:

```python
{
  "open":          {"investigating"},
  "investigating": {"resolved", "accepted", "escalated"},
  "escalated":     {"investigating"},
  "resolved":      {},
  "accepted":      {},
}
```

- Terminal statuses are reachable **only** through `POST …/resolve`,
  which requires a resolution record — you can't mark "resolved" without
  saying why.
- Every mutation appends an `exception_events` row and an audit entry in
  the same transaction.
- Invalid transitions return `409 INVALID_TRANSITION` naming both states.

## Statuses

| Status | Meaning |
|---|---|
| `open` | Awaiting investigation |
| `investigating` | An analyst is on it |
| `resolved` | The discrepancy was addressed |
| `accepted` | Difference reviewed and accepted with justification |
| `escalated` | Needs higher attention; can return to investigating |

## Resolution records

`exception_resolutions` — one per exception (unique index), containing:

- `category` — controlled vocabulary: `provider_settlement_delay`,
  `provider_report_correction`, `internal_transaction_correction`,
  `duplicate_confirmed`, `fee_discrepancy_explained`,
  `refund_timing_difference`, `accepted_timing_difference`, `other`
- `outcome` — `resolved` | `accepted`
- `explanation` (required), `supporting_notes`, `external_reference`
- `resolved_by`, `resolved_at`, optional `evidence` JSONB

## Append-only companions

| Table | Purpose |
|---|---|
| `exception_events` | Status changes, assignments, resolutions — with actor, from/to, detail |
| `exception_notes` | Free-form analyst notes (no update/delete paths exist) |
| `exception_resolutions` | The terminal resolution record |

History is ordered by a `seq` identity column — rows written in one
transaction share `created_at`, so `seq` is the truthful ordering key.

## The governed bulk-accept

Period close can accept outstanding exceptions *only* with an explicit
`accept_outstanding_reason`. This is an authorized override, not a
normal transition — every affected exception gets a resolution record
and an event saying *"accepted on close of period PER-NNNNNN: reason"*,
plus a `period_events` row listing every exception id. The override is
impossible to hide.

## API

```
GET   /api/v1/exceptions               filters: status, type, severity, assignee, run
GET   /api/v1/exceptions/{id}          detail + embedded resolution
GET   /api/v1/exceptions/{id}/events   full history
GET   /api/v1/exceptions/{id}/notes
POST  /api/v1/exceptions/{id}/notes
POST  /api/v1/exceptions/{id}/transition   {to_status: investigating|escalated}
POST  /api/v1/exceptions/{id}/assign       {user_id} — same-org only
POST  /api/v1/exceptions/{id}/resolve      {outcome, category, explanation, …}
```

Analyst/finance-manager/administrator roles can write; auditor is
read-only.
