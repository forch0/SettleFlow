"""The deterministic matching pipeline (spec §6.2 stages 1-3 + duplicates).

Determinism contract:
- every candidate set is iterated in a fixed sorted order
  (normalized_reference, transaction_date, id);
- no wall-clock reads — ``ctx.run_at`` is the only "now";
- integer minor units only; no floats anywhere;
- rule configuration arrives inside ``ctx`` (snapshotted at run creation).

Stages compose as functions over unmatched pools; consumed records leave
the pool. Stages 4-6 (group/fallback matching) and fee evaluation land in
Phase 4 - the stage functions are the extension points.
"""

import uuid
from datetime import datetime

from app.modules.exceptions.models import ExceptionSeverity, ExceptionType
from app.modules.reconciliation.engine.types import (
    NORMALIZATION_VERSION,
    Check,
    EngineContext,
    EngineRecord,
    EngineResult,
    ExceptionDraft,
    MatchDecision,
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
    observed_amount = (
        provider.gross_amount_minor
        if provider.gross_amount_minor is not None
        else provider.amount_minor
    )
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
            observed_amount,
            internal.amount_minor == observed_amount,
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


def _match_and_classify(
    internal: EngineRecord,
    provider: EngineRecord,
    rule: str,
    ctx: EngineContext,
    extra_evidence: dict,
) -> tuple[MatchDecision, ExceptionDraft | None]:
    """Consume a related pair: emit the match decision plus an exception if
    the financial verification found an unexplained difference."""
    checks = _financial_checks(internal, provider)
    mismatch_type = _primary_mismatch(checks)
    provider_amount = (
        provider.gross_amount_minor
        if provider.gross_amount_minor is not None
        else provider.amount_minor
    )

    if mismatch_type is None:
        decision = MatchDecision(
            match_type=MatchType.ONE_TO_ONE.value,
            outcome=MatchOutcome.EXACT_MATCH.value,
            rule=rule,
            rule_version=ctx.matching_rules_version,
            internal_ids=[internal.id],
            provider_ids=[provider.id],
            evidence=_evidence(
                rule, MatchOutcome.EXACT_MATCH.value, checks, ctx, **extra_evidence
            ),
        )
        return decision, None

    decision = MatchDecision(
        match_type=MatchType.ONE_TO_ONE.value,
        outcome=MatchOutcome.MISMATCH.value,
        rule=rule,
        rule_version=ctx.matching_rules_version,
        internal_ids=[internal.id],
        provider_ids=[provider.id],
        evidence=_evidence(
            rule, MatchOutcome.MISMATCH.value, checks, ctx, **extra_evidence
        ),
    )
    draft = ExceptionDraft(
        exception_type=mismatch_type,
        severity=_SEVERITY_BY_TYPE[mismatch_type],
        internal_id=internal.id,
        provider_id=provider.id,
        expected_amount_minor=internal.amount_minor,
        observed_amount_minor=provider_amount,
        currency=internal.currency,
        evidence=_evidence(
            rule, MatchOutcome.MISMATCH.value, checks, ctx, **extra_evidence
        ),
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


def _classify_unmatched(
    remaining_internal: list[EngineRecord],
    provider_pool: list[EngineRecord],
    ctx: EngineContext,
) -> list[ExceptionDraft]:
    drafts: list[ExceptionDraft] = []
    for record in remaining_internal:
        if record.transaction_status not in _SETTLE_EXPECTED_STATUSES:
            continue
        drafts.append(
            ExceptionDraft(
                exception_type=ExceptionType.MISSING_SETTLEMENT.value,
                severity=_SEVERITY_BY_TYPE[ExceptionType.MISSING_SETTLEMENT.value],
                internal_id=record.id,
                provider_id=None,
                expected_amount_minor=record.amount_minor,
                observed_amount_minor=None,
                currency=record.currency,
                evidence={
                    "rule": "UNMATCHED_CLASSIFICATION",
                    "outcome": "unmatched",
                    "reason": "successful internal transaction has no "
                    "provider settlement",
                    "reference": record.normalized_reference,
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
