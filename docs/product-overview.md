# Product Overview

SettleFlow is a financial reconciliation and settlement operations engine.
It answers one question exhaustively: *for every transaction the business
recorded, did the payment provider actually settle the money — and if not,
why not?*

## The problem it solves

Finance teams reconcile two worlds that never quite agree:

- **Internal records** — what the business believes happened (successful
  charges, refunds, payouts).
- **Provider settlement reports** — what actually arrived in the bank.

Between them live all the real-world messiness:

- A successful internal payment is simply *absent* from the settlement file
  (missing or merely late).
- The provider deducts a fee before settling, so amounts never match gross.
- Several transactions settle as one entry; one transaction settles as
  several legs.
- References drift: providers prefix, truncate, or reformat identifiers.
- The same record appears twice; files get re-uploaded; reports arrive late.

Manual spreadsheet reconciliation of this is slow, unauditable, and
unprovable. SettleFlow automates it and — more importantly — *explains*
every decision it makes.

## What it does

1. **Ingests** internal exports and provider reports (CSV/XLSX) through a
   column-mapped, versioned import pipeline with full error capture and
   deduplication.
2. **Normalizes** every record into a canonical transaction model —
   integer minor units, typed statuses, normalized references.
3. **Reconciles** through a deterministic multi-stage engine: reference
   matching → financial verification → alias rules → group matching →
   controlled fallback → classification.
4. **Accounts for fees** via configured, versioned fee rules — a reduced
   settlement matching the expected net is a `fee_adjusted_match`, not a
   mystery.
5. **Surfaces exceptions** — everything it cannot cleanly reconcile becomes
   a typed, severity-ranked operational record, not a silent gap.
6. **Governs the workflow** — exceptions move through a validated lifecycle
   (open → investigating → resolved/accepted/escalated) with append-only
   notes, events, and resolution records.
7. **Closes periods** — settlement windows can only close when every run
   is finished and every exception is resolved or explicitly accepted with
   a documented reason.

## Design principles

- **Determinism**: identical inputs always produce identical outcomes.
  The matching engine is a pure function — no database, no clock, no
  randomness — so results are reproducible and auditable.
- **Explainability**: every match and every exception carries structured
  evidence: which rule applied, which fields matched or differed, which
  rule version was used.
- **Idempotency**: uploads dedupe by content hash, job claiming is an
  atomic SQL update, unique constraints are the final backstop — retries
  and duplicate deliveries are safe by construction.
- **Append-only history**: audit logs, exception events, notes,
  resolutions, and period events are never updated or deleted. History
  cannot be erased by changing a status.
- **Tenant isolation**: every operational row carries `organization_id`;
  every read is scoped; cross-organization access returns 404.

## Who it serves

- **Finance managers** — close periods, accept or escalate exceptions.
- **Analysts** — triage the exception queue, investigate, resolve, note.
- **Auditors** — read-only access to every decision, its evidence, and its
  full history.
