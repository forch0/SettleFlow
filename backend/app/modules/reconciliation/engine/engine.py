"""The deterministic matching pipeline (spec §6.2, stages 0-6).

Determinism contract:
- every candidate set is iterated in a fixed sorted order
  (normalized_reference, transaction_date, id);
- no wall-clock reads — ``ctx.run_at`` is the only "now";
- integer minor units only; no floats anywhere;
- rule configuration arrives inside ``ctx`` (snapshotted at run creation).

Stages compose as functions over unmatched pools; consumed records leave
the pool: duplicates -> reference -> alias -> 1:N -> N:1 -> fallback ->
unmatched classification.
"""

import uuid
from collections.abc import Callable
from datetime import datetime

from app.modules.exceptions.models import ExceptionSeverity, ExceptionType
from app.modules.reconciliation.engine.fees import applies as fee_applies
from app.modules.reconciliation.engine.fees import expected_fee
from app.modules.reconciliation.engine.groups import (
    bounded_subset_sum,
    observed_amount,
    shares_group,
)
from app.modules.reconciliation.engine.types import (
    NORMALIZATION_VERSION,
    Check,
    EngineContext,
    EngineRecord,
    EngineResult,
    ExceptionDraft,
    MatchDecision,
    SettlementLeg,
)
from app.modules.reconciliation.models import MatchOutcome, MatchType
from app.shared.normalization import normalize_reference

_SEVERITY_BY_TYPE: dict[str, str] = {
    ExceptionType.MISSING_SETTLEMENT.value: ExceptionSeverity.HIGH.value,
    ExceptionType.UNKNOWN_PROVIDER_TRANSACTION.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.AMOUNT_MISMATCH.value: ExceptionSeverity.HIGH.value,
    ExceptionType.CURRENCY_MISMATCH.value: ExceptionSeverity.HIGH.value,
    ExceptionType.DUPLICATE_INTERNAL_RECORD.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.DUPLICATE_PROVIDER_RECORD.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.FEE_DISCREPANCY.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.PARTIAL_SETTLEMENT.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.DELAYED_SETTLEMENT.value: ExceptionSeverity.HIGH.value,
    ExceptionType.STATUS_MISMATCH.value: ExceptionSeverity.MEDIUM.value,
    ExceptionType.POTENTIAL_MATCH.value: ExceptionSeverity.LOW.value,
    ExceptionType.AWAITING_SETTLEMENT.value: ExceptionSeverity.LOW.value,
}

# Settlement only makes sense for transactions that succeeded internally.
_SETTLE_EXPECTED_STATUSES = frozenset({"successful"})


def _sort_key(record: EngineRecord) -> tuple[str, datetime, str]:
    return (
        record.normalized_reference,
        record.transaction_date,
        str(record.id),
    )


def _financial_checks(
    internal: EngineRecord, provider: EngineRecord
) -> list[Check]:
    """Stage 2: compare the financial fields of a reference-matched pair.

    The provider's *observed* amount for equality is its gross when the file
    supplies one, else its amount — matching the internal transaction amount
    is the strict default; fee rules (Phase 4) adjust expectations, never
    the source values.
    """
    provider_observed = observed_amount(provider)
    return [
        Check(
            "reference",
            internal.normalized_reference,
            provider.normalized_reference,
            internal.normalized_reference == provider.normalized_reference,
        ),
        Check(
            "amount_minor",
            internal.amount_minor,
            provider_observed,
            internal.amount_minor == provider_observed,
        ),
        Check(
            "currency",
            internal.currency,
            provider.currency,
            internal.currency == provider.currency,
        ),
        Check(
            "transaction_status",
            internal.transaction_status,
            provider.transaction_status,
            internal.transaction_status == provider.transaction_status,
        ),
        Check(
            "transaction_date",
            internal.transaction_date.isoformat(),
            provider.transaction_date.isoformat(),
            internal.transaction_date == provider.transaction_date,
        ),
    ]


def _primary_mismatch(checks: list[Check]) -> str | None:
    """The decisive failing check, by precedence: currency → amount → status.

    Date differences are recorded in evidence but never disqualify a match —
    provider settlement routinely posts days after the transaction date.
    """
    by_field = {check.field: check for check in checks}
    for field, exc in (
        ("currency", ExceptionType.CURRENCY_MISMATCH),
        ("amount_minor", ExceptionType.AMOUNT_MISMATCH),
        ("transaction_status", ExceptionType.STATUS_MISMATCH),
    ):
        if field in by_field and not by_field[field].passed:
            return exc.value
    return None


def _evidence(
    rule: str,
    outcome: str,
    checks: list[Check],
    ctx: EngineContext,
    **extra: object,
) -> dict:
    return {
        "rule": rule,
        "outcome": outcome,
        "checks": [check.as_dict() for check in checks],
        "rule_version": ctx.matching_rules_version,
        "normalization_version": NORMALIZATION_VERSION,
        **extra,
    }


def _expected_settlement(internal: EngineRecord, ctx: EngineContext) -> int:
    """What the provider should settle: amount net of the configured fee."""
    if ctx.fee_config is not None and fee_applies(
        ctx.fee_config, internal.transaction_status
    ):
        return internal.amount_minor - expected_fee(
            internal.amount_minor, ctx.fee_config
        )
    return internal.amount_minor


def _settlement_leg(
    internal: EngineRecord,
    provider: EngineRecord,
    ctx: EngineContext,
    *,
    fee_explained: bool,
) -> SettlementLeg:
    """The persisted settlement entry a successful match leg implies."""
    provider_amount = observed_amount(provider)
    if fee_explained and ctx.fee_config is not None:
        fee = expected_fee(internal.amount_minor, ctx.fee_config)
        gross = internal.amount_minor
    else:
        fee = provider.fee_amount_minor or 0
        gross = provider_amount
    return SettlementLeg(
        internal_id=internal.id,
        provider_id=provider.id,
        gross_amount_minor=gross,
        fee_amount_minor=fee,
        net_amount_minor=provider.net_amount_minor or provider_amount,
        settled_amount_minor=provider_amount,
        currency=internal.currency,
        settlement_date=provider.settlement_date,
    )


def _match_and_classify(
    internal: EngineRecord,
    provider: EngineRecord,
    rule: str,
    ctx: EngineContext,
    extra_evidence: dict,
) -> tuple[MatchDecision, ExceptionDraft | None]:
    """Consume a related pair: emit the match decision plus an exception if
    the financial verification found an unexplained difference.

    When a fee rule applies, a reduced provider amount that equals the
    expected net produces FEE_ADJUSTED_MATCH; a provider-reported deduction
    inconsistent with the rule produces FEE_DISCREPANCY instead of the
    generic amount mismatch.
    """
    checks = _financial_checks(internal, provider)
    mismatch_type = _primary_mismatch(checks)
    provider_amount = observed_amount(provider)
    outcome = MatchOutcome.EXACT_MATCH.value
    draft: ExceptionDraft | None = None
    fee_explained = False

    if mismatch_type == ExceptionType.AMOUNT_MISMATCH.value and (
        ctx.fee_config is not None
        and fee_applies(ctx.fee_config, internal.transaction_status)
    ):
        fee = expected_fee(internal.amount_minor, ctx.fee_config)
        expected_net = internal.amount_minor - fee
        implied_deduction = internal.amount_minor - provider_amount
        checks.append(
            Check(
                "expected_fee_minor",
                fee,
                provider.fee_amount_minor
                if provider.fee_amount_minor is not None
                else implied_deduction,
                (provider.fee_amount_minor or implied_deduction) == fee,
            )
        )
        checks.append(
            Check(
                "expected_net_amount_minor",
                expected_net,
                provider_amount,
                provider_amount == expected_net,
            )
        )
        if provider_amount == expected_net:
            outcome = MatchOutcome.FEE_ADJUSTED_MATCH.value
            mismatch_type = None
            fee_explained = True
        elif (
            provider.fee_amount_minor is not None
            or provider.net_amount_minor is not None
        ):
            # Provider reported its own fee/net breakdown and it disagrees
            # with the configured rule — a fee discrepancy, not a bare gap.
            mismatch_type = ExceptionType.FEE_DISCREPANCY.value

    if mismatch_type is not None:
        outcome = MatchOutcome.MISMATCH.value
        draft = ExceptionDraft(
            exception_type=mismatch_type,
            severity=_SEVERITY_BY_TYPE[mismatch_type],
            internal_id=internal.id,
            provider_id=provider.id,
            expected_amount_minor=internal.amount_minor,
            observed_amount_minor=provider_amount,
            currency=internal.currency,
            evidence=_evidence(rule, outcome, checks, ctx, **extra_evidence),
        )

    legs = (
        [
            _settlement_leg(
                internal, provider, ctx, fee_explained=fee_explained
            )
        ]
        if outcome != MatchOutcome.MISMATCH.value
        else []
    )
    decision = MatchDecision(
        match_type=MatchType.ONE_TO_ONE.value,
        outcome=outcome,
        rule=rule,
        rule_version=ctx.matching_rules_version,
        internal_ids=[internal.id],
        provider_ids=[provider.id],
        evidence=_evidence(rule, outcome, checks, ctx, **extra_evidence),
        settlement_legs=legs,
    )
    return decision, draft


def _apply_alias(rule_transform: str, argument: str, value: str) -> str | None:
    if rule_transform == "identity":
        return value
    if rule_transform == "strip_prefix":
        return value[len(argument) :] if value.startswith(argument) else None
    if rule_transform == "strip_suffix":
        return (
            value[: -len(argument)]
            if argument and value.endswith(argument)
            else None
        )
    return None


class _MatchSink:
    """Collects match decisions + their exception drafts + consumed ids."""

    def __init__(self) -> None:
        self.decisions: list[MatchDecision] = []
        self.drafts: list[ExceptionDraft] = []
        self.internal_ids: set[uuid.UUID] = set()
        self.provider_ids: set[uuid.UUID] = set()

    def consume(
        self,
        pair: tuple[MatchDecision, ExceptionDraft | None],
        *,
        internal_id: uuid.UUID,
        provider_id: uuid.UUID,
    ) -> None:
        decision, draft = pair
        self.decisions.append(decision)
        if draft is not None:
            self.drafts.append(draft)
        self.internal_ids.add(internal_id)
        self.provider_ids.add(provider_id)

    def consume_direct(
        self,
        decision: MatchDecision,
        *,
        internal_id: uuid.UUID,
        provider_ids: list[uuid.UUID],
    ) -> None:
        self.decisions.append(decision)
        self.internal_ids.add(internal_id)
        self.provider_ids.update(provider_ids)


def _duplicate_draft(record: EngineRecord, internal: bool, ctx: EngineContext) -> ExceptionDraft:
    exc_type = (
        ExceptionType.DUPLICATE_INTERNAL_RECORD
        if internal
        else ExceptionType.DUPLICATE_PROVIDER_RECORD
    )
    return ExceptionDraft(
        exception_type=exc_type.value,
        severity=_SEVERITY_BY_TYPE[exc_type.value],
        internal_id=record.id if internal else None,
        provider_id=None if internal else record.id,
        expected_amount_minor=record.amount_minor,
        observed_amount_minor=record.amount_minor,
        currency=record.currency,
        evidence={
            "rule": "IDENTITY_ANALYSIS",
            "outcome": "duplicate",
            "duplicate_of_id": (
                str(record.duplicate_of_id) if record.duplicate_of_id else None
            ),
            "reference": record.normalized_reference,
            "rule_version": ctx.matching_rules_version,
        },
    )


def _identity_split(
    records: list[EngineRecord], internal: bool, ctx: EngineContext
) -> tuple[list[EngineRecord], list[ExceptionDraft]]:
    """Separate matchable records from flagged duplicates.

    Flagged duplicates are evidence, not candidates - the first-seen row
    remains matchable while each repeat becomes a DUPLICATE_* exception.
    """
    pool: list[EngineRecord] = []
    drafts: list[ExceptionDraft] = []
    for record in records:
        if record.is_duplicate:
            drafts.append(_duplicate_draft(record, internal, ctx))
        else:
            pool.append(record)
    return pool, drafts


def _stage_reference_matching(
    internal_pool: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> list[EngineRecord]:
    """Stages 1+2: exact normalized-reference probe, then financial verify."""
    provider_index: dict[str, EngineRecord] = {}
    for record in provider_pool:
        provider_index.setdefault(record.normalized_reference, record)

    remaining: list[EngineRecord] = []
    for record in internal_pool:
        candidate = provider_index.get(record.normalized_reference)
        if candidate is None or candidate.id in matched.provider_ids:
            remaining.append(record)
            continue
        matched.consume(
            _match_and_classify(
                record, candidate, "REFERENCE_AMOUNT_CURRENCY", ctx, {"stage": 1}
            ),
            internal_id=record.id,
            provider_id=candidate.id,
        )
    return remaining


def _stage_alias_matching(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> tuple[list[EngineRecord], list[EngineRecord]]:
    """Stage 3: configured reference aliases.

    Alias values are normalized the same way as real references before
    probing; the exact rule used is recorded in the evidence.
    """
    if not (ctx.alias_rules and remaining_internal and provider_pool):
        return remaining_internal, provider_pool

    internal_index = {r.normalized_reference: r for r in remaining_internal}
    used_internal: set[uuid.UUID] = set()

    for record in provider_pool:
        for alias in ctx.alias_rules:
            raw = getattr(record, alias.field, None)
            if not raw:
                continue
            aliased = _apply_alias(alias.transform, alias.argument, raw)
            if not aliased:
                continue
            hit = internal_index.get(normalize_reference(aliased))
            if hit is None or hit.id in used_internal:
                continue
            used_internal.add(hit.id)
            matched.consume(
                _match_and_classify(
                    hit,
                    record,
                    f"ALIAS:{alias.id}",
                    ctx,
                    {
                        "stage": 3,
                        "alias_rule": alias.id,
                        "alias_field": alias.field,
                    },
                ),
                internal_id=hit.id,
                provider_id=record.id,
            )
            break

    remaining = [r for r in remaining_internal if r.id not in used_internal]
    provider_pool = [r for r in provider_pool if r.id not in matched.provider_ids]
    return remaining, provider_pool


def _group_candidates(
    record: EngineRecord, pool: list[EngineRecord], used_ids: set[uuid.UUID]
) -> list[EngineRecord]:
    return [
        p
        for p in pool
        if p.id not in used_ids
        and p.currency == record.currency
        and shares_group(record, p)
    ]


def _group_checks(
    record: EngineRecord,
    members: list[EngineRecord],
    target: int,
    member_value: Callable[[EngineRecord], int],
) -> list[Check]:
    return [
        Check(
            "grouped_amount_minor",
            target,
            sum(member_value(p) for p in members),
            True,
        ),
        Check(
            "member_references",
            record.normalized_reference,
            [p.normalized_reference for p in members],
            True,
        ),
    ]


def _grouping_key(record: EngineRecord) -> str:
    return (
        "settlement_batch_reference"
        if record.settlement_batch_reference
        else "transaction_date_window"
    )


def _stage_one_to_many(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> list[EngineRecord]:
    """Stage 4: one internal transaction settled by many provider legs."""
    still_internal: list[EngineRecord] = []
    for record in remaining_internal:
        candidates = _group_candidates(record, provider_pool, matched.provider_ids)
        if not candidates:
            still_internal.append(record)
            continue
        if len(candidates) > ctx.max_group_candidates:
            matched.drafts.append(
                _potential_match_draft(
                    record,
                    candidates[0],
                    ctx,
                    reason="group candidate set exceeds bounded search limit",
                    candidate_count=len(candidates),
                )
            )
            continue

        target = _expected_settlement(record, ctx)
        subset = bounded_subset_sum(
            sorted(candidates, key=_sort_key),
            target,
            max_size=ctx.max_group_size,
        )
        if subset is None or len(subset) < 2:
            still_internal.append(record)
            continue

        decision = MatchDecision(
            match_type=MatchType.ONE_TO_MANY.value,
            outcome=MatchOutcome.GROUP_MATCH.value,
            rule="GROUP",
            rule_version=ctx.matching_rules_version,
            internal_ids=[record.id],
            provider_ids=[p.id for p in subset],
            evidence=_evidence(
                "GROUP",
                MatchOutcome.GROUP_MATCH.value,
                _group_checks(record, subset, target, observed_amount),
                ctx,
                stage=4,
                grouping_key=_grouping_key(record),
                member_count=len(subset),
            ),
            settlement_legs=[
                _settlement_leg(
                    record, p, ctx, fee_explained=ctx.fee_config is not None
                )
                for p in subset
            ],
        )
        matched.consume_direct(
            decision, internal_id=record.id, provider_ids=[p.id for p in subset]
        )
    return still_internal


def _stage_many_to_one(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> tuple[list[EngineRecord], list[EngineRecord]]:
    """Stage 5: one provider settlement covering many internal transactions."""
    provider_remaining: list[EngineRecord] = []
    for record in provider_pool:
        if record.id in matched.provider_ids:
            continue
        candidates = _group_candidates(record, remaining_internal, matched.internal_ids)
        if not candidates:
            provider_remaining.append(record)
            continue
        if len(candidates) > ctx.max_group_candidates:
            matched.drafts.append(
                _potential_match_draft(
                    candidates[0],
                    record,
                    ctx,
                    reason="group candidate set exceeds bounded search limit",
                    candidate_count=len(candidates),
                )
            )
            provider_remaining.append(record)
            continue

        target = observed_amount(record)
        expected_values = {
            i.id: _expected_settlement(i, ctx) for i in candidates
        }

        def expected_value(
            r: EngineRecord, ev: dict[uuid.UUID, int] = expected_values
        ) -> int:
            return ev[r.id]

        subset = bounded_subset_sum(
            sorted(candidates, key=_sort_key),
            target,
            max_size=ctx.max_group_size,
            value=expected_value,
        )
        if subset is None or len(subset) < 2:
            provider_remaining.append(record)
            continue

        decision = MatchDecision(
            match_type=MatchType.MANY_TO_ONE.value,
            outcome=MatchOutcome.GROUP_MATCH.value,
            rule="GROUP",
            rule_version=ctx.matching_rules_version,
            internal_ids=[i.id for i in subset],
            provider_ids=[record.id],
            evidence=_evidence(
                "GROUP",
                MatchOutcome.GROUP_MATCH.value,
                _group_checks(record, subset, target, expected_value),
                ctx,
                stage=5,
                grouping_key=_grouping_key(record),
                member_count=len(subset),
            ),
            settlement_legs=[
                _settlement_leg(
                    i, record, ctx, fee_explained=ctx.fee_config is not None
                )
                for i in subset
            ],
        )
        for i in subset:
            matched.internal_ids.add(i.id)
        matched.provider_ids.add(record.id)
        matched.decisions.append(decision)

    return (
        [r for r in remaining_internal if r.id not in matched.internal_ids],
        provider_remaining,
    )


def _stage_group_matching(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> tuple[list[EngineRecord], list[EngineRecord]]:
    """Stages 4+5: bounded grouped matching.

    Candidates must share a grouping key (batch reference, else same-day +
    currency). Subset-sum is bounded by ``max_group_size`` legs and a hard
    node budget; oversized candidate sets degrade to POTENTIAL_MATCH for
    human review instead of being searched.
    """
    if not (remaining_internal and provider_pool):
        return remaining_internal, provider_pool
    remaining_internal = _stage_one_to_many(
        remaining_internal, provider_pool, ctx, matched
    )
    return _stage_many_to_one(
        remaining_internal, provider_pool, ctx, matched
    )


def _potential_match_draft(
    internal: EngineRecord,
    provider: EngineRecord,
    ctx: EngineContext,
    *,
    reason: str,
    candidate_count: int,
) -> ExceptionDraft:
    return ExceptionDraft(
        exception_type=ExceptionType.POTENTIAL_MATCH.value,
        severity=_SEVERITY_BY_TYPE[ExceptionType.POTENTIAL_MATCH.value],
        internal_id=internal.id,
        provider_id=provider.id,
        expected_amount_minor=internal.amount_minor,
        observed_amount_minor=observed_amount(provider),
        currency=internal.currency,
        evidence={
            "rule": "POTENTIAL_MATCH",
            "outcome": "potential_match",
            "reason": reason,
            "candidate_count": candidate_count,
            "internal_reference": internal.normalized_reference,
            "provider_reference": provider.normalized_reference,
            "rule_version": ctx.matching_rules_version,
        },
    )


def _stage_fallback(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
    matched: _MatchSink,
) -> tuple[list[EngineRecord], list[EngineRecord]]:
    """Stage 6: controlled fallback — never auto-accepted.

    Amount + currency + a settlement window nominate exactly one candidate
    pair as POTENTIAL_MATCH for review; both records are consumed out of the
    unmatched classification since they are now *related*, not lost.
    """
    if not (remaining_internal and provider_pool):
        return remaining_internal, provider_pool

    window = ctx.fallback_window_days
    still_internal: list[EngineRecord] = []
    for record in remaining_internal:
        if record.transaction_status not in _SETTLE_EXPECTED_STATUSES:
            still_internal.append(record)
            continue
        expected = _expected_settlement(record, ctx)
        candidates = [
            p
            for p in provider_pool
            if p.id not in matched.provider_ids
            and p.currency == record.currency
            and observed_amount(p) == expected
            and abs((p.transaction_date - record.transaction_date).days) <= window
        ]
        if not candidates:
            still_internal.append(record)
            continue
        # Best candidate: closest transaction date, then smallest id.
        best = min(
            candidates,
            key=lambda p: (
                abs((p.transaction_date - record.transaction_date).days),
                str(p.id),
            ),
        )
        matched.drafts.append(
            _potential_match_draft(
                record,
                best,
                ctx,
                reason="fallback candidate: amount, currency and settlement "
                "window agree",
                candidate_count=len(candidates),
            )
        )
        matched.provider_ids.add(best.id)
        matched.internal_ids.add(record.id)
        matched.decisions.append(
            MatchDecision(
                match_type=MatchType.ONE_TO_ONE.value,
                outcome=MatchOutcome.POTENTIAL_MATCH.value,
                rule="FALLBACK_AMOUNT_CURRENCY_WINDOW",
                rule_version=ctx.matching_rules_version,
                internal_ids=[record.id],
                provider_ids=[best.id],
                evidence=_evidence(
                    "FALLBACK_AMOUNT_CURRENCY_WINDOW",
                    MatchOutcome.POTENTIAL_MATCH.value,
                    [
                        Check("amount_minor", expected, observed_amount(best), True),
                        Check("currency", record.currency, best.currency, True),
                        Check(
                            "transaction_date",
                            record.transaction_date.isoformat(),
                            best.transaction_date.isoformat(),
                            True,
                        ),
                    ],
                    ctx,
                    stage=6,
                    fallback=True,
                    candidate_count=len(candidates),
                ),
            )
        )

    provider_pool = [r for r in provider_pool if r.id not in matched.provider_ids]
    return still_internal, provider_pool


def _classify_unmatched(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
) -> list[ExceptionDraft]:
    drafts: list[ExceptionDraft] = []
    for record in remaining_internal:
        if record.transaction_status not in _SETTLE_EXPECTED_STATUSES:
            continue
        overdue = (
            ctx.run_at - record.transaction_date
        ).days > ctx.settlement_grace_days
        exc_type = (
            ExceptionType.MISSING_SETTLEMENT
            if overdue
            else ExceptionType.AWAITING_SETTLEMENT
        )
        drafts.append(
            ExceptionDraft(
                exception_type=exc_type.value,
                severity=_SEVERITY_BY_TYPE[exc_type.value],
                internal_id=record.id,
                provider_id=None,
                expected_amount_minor=_expected_settlement(record, ctx),
                observed_amount_minor=None,
                currency=record.currency,
                evidence={
                    "rule": "UNMATCHED_CLASSIFICATION",
                    "outcome": "unmatched",
                    "reason": (
                        "successful internal transaction past grace period "
                        "has no provider settlement"
                        if overdue
                        else "successful internal transaction within grace "
                        "period has no provider settlement yet"
                    ),
                    "reference": record.normalized_reference,
                    "grace_days": ctx.settlement_grace_days,
                    "rule_version": ctx.matching_rules_version,
                },
            )
        )

    for record in provider_pool:
        drafts.append(
            ExceptionDraft(
                exception_type=ExceptionType.UNKNOWN_PROVIDER_TRANSACTION.value,
                severity=_SEVERITY_BY_TYPE[
                    ExceptionType.UNKNOWN_PROVIDER_TRANSACTION.value
                ],
                internal_id=None,
                provider_id=record.id,
                expected_amount_minor=None,
                observed_amount_minor=record.amount_minor,
                currency=record.currency,
                evidence={
                    "rule": "UNMATCHED_CLASSIFICATION",
                    "outcome": "unmatched",
                    "reason": "provider reports an unrecognized transaction",
                    "reference": record.normalized_reference,
                    "rule_version": ctx.matching_rules_version,
                },
            )
        )
    return drafts


def run_matching(
    internal_records: list[EngineRecord],
    provider_records: list[EngineRecord],
    ctx: EngineContext,
) -> EngineResult:
    exceptions: list[ExceptionDraft] = []
    matched = _MatchSink()

    # Identity analysis first (spec step 4): duplicates become exceptions.
    internal_pool, dup_i = _identity_split(
        sorted(internal_records, key=_sort_key), internal=True, ctx=ctx
    )
    provider_pool, dup_p = _identity_split(
        sorted(provider_records, key=_sort_key), internal=False, ctx=ctx
    )
    exceptions.extend(dup_i)
    exceptions.extend(dup_p)

    remaining_internal = _stage_reference_matching(
        internal_pool, provider_pool, ctx, matched
    )
    provider_pool = [r for r in provider_pool if r.id not in matched.provider_ids]
    remaining_internal, provider_pool = _stage_alias_matching(
        remaining_internal, provider_pool, ctx, matched
    )
    remaining_internal, provider_pool = _stage_group_matching(
        remaining_internal, provider_pool, ctx, matched
    )
    remaining_internal, provider_pool = _stage_fallback(
        remaining_internal, provider_pool, ctx, matched
    )
    exceptions.extend(matched.drafts)
    exceptions.extend(_classify_unmatched(remaining_internal, provider_pool, ctx))

    return EngineResult(
        matches=matched.decisions,
        exceptions=exceptions,
        matched_internal_ids=matched.internal_ids,
        matched_provider_ids=matched.provider_ids,
        unmatched_internal_ids=[r.id for r in remaining_internal],
        unmatched_provider_ids=[r.id for r in provider_pool],
    )
