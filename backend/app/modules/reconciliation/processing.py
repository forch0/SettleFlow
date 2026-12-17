"""Worker-side reconciliation execution.

Same transaction discipline as imports: matches, match items, exceptions,
run counters, and job completion commit in ONE transaction — a crash rolls
everything back and a retry starts clean.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.counters import next_reference
from app.modules.exceptions.models import ReconciliationException
from app.modules.providers.models import Provider
from app.modules.reconciliation.engine import (
    AliasRule,
    EngineContext,
    EngineRecord,
    run_matching,
)
from app.modules.reconciliation.engine.fees import (
    expected_fee,
    parse_fee_config,
)
from app.modules.reconciliation.models import (
    MatchOutcome,
    ReconciliationMatch,
    ReconciliationMatchItem,
    ReconciliationRun,
    RunStatus,
)
from app.modules.settlements.models import TransactionSettlement
from app.modules.transactions.models import SettlementState, Transaction
from app.workers.jobs import claim_job, complete_job, fail_job, worker_id
from app.workers.models import Job

logger = logging.getLogger("settleflow.reconciliation")


def _to_engine_record(t: Transaction) -> EngineRecord:
    return EngineRecord(
        id=t.id,
        external_reference=t.external_reference,
        normalized_reference=t.normalized_reference,
        amount_minor=t.amount_minor,
        currency=t.currency,
        gross_amount_minor=t.gross_amount_minor,
        fee_amount_minor=t.fee_amount_minor,
        net_amount_minor=t.net_amount_minor,
        transaction_status=t.transaction_status,
        transaction_date=t.transaction_date,
        settlement_date=t.settlement_date,
        provider_reference=t.provider_reference,
        settlement_batch_reference=t.settlement_batch_reference,
        is_duplicate=t.is_duplicate,
        duplicate_of_id=t.duplicate_of_id,
        row_number=t.row_number,
    )


def _alias_rules(snapshot: dict[str, Any] | None) -> tuple[AliasRule, ...]:
    """Reconstruct stage-3 rules from the run's pinned snapshot."""
    raw = (snapshot or {}).get("reference_aliases") or []
    rules = []
    for index, rule in enumerate(raw):
        if not isinstance(rule, dict):
            continue
        field = rule.get("field") or "provider_reference"
        if field not in ("provider_reference", "external_reference"):
            continue
        rules.append(
            AliasRule(
                id=str(rule.get("id") or f"alias_{index}"),
                field=field,
                transform=str(rule.get("transform") or "identity"),
                argument=str(rule.get("argument") or ""),
            )
        )
    return tuple(rules)


def _load_records(
    db: Session, run: ReconciliationRun
) -> tuple[list[EngineRecord], list[EngineRecord]]:
    """Eligible records for both legs — deterministic ordering, duplicates
    included (the engine classifies them; filtering would lose evidence)."""
    order = (
        Transaction.normalized_reference,
        Transaction.transaction_date,
        Transaction.id,
    )
    internal = db.scalars(
        select(Transaction)
        .where(
            Transaction.import_id == run.internal_import_id,
            Transaction.source == "internal",
        )
        .order_by(*order)
    ).all()
    provider = db.scalars(
        select(Transaction)
        .where(
            Transaction.import_id == run.provider_import_id,
            Transaction.source == "provider",
        )
        .order_by(*order)
    ).all()
    return (
        [_to_engine_record(t) for t in internal],
        [_to_engine_record(t) for t in provider],
    )


def process_run_job(
    db: Session, job_id: uuid.UUID, *, job_session: Session | None = None
) -> str:
    """Claim and execute a ``reconciliation.execute`` job."""
    owner = worker_id()
    job = claim_job(db, job_id, owner)
    if job is None:
        return "already_claimed"
    db.commit()

    run = db.get(ReconciliationRun, uuid.UUID(str(job.resource_id)))
    if run is None:
        fail_job(db, job_id, owner, "reconciliation run missing", retryable=False)
        db.commit()
        return "failed"

    try:
        _execute_run(db, job, run, owner)
        complete_job(db, job_id, owner)
        db.commit()
        return "done"
    except Exception as exc:
        # Capture the id before rollback expires the instance.
        run_id = run.id
        db.rollback()
        logger.exception("reconciliation run %s failed", run_id)
        run = db.get(ReconciliationRun, run_id)
        if run is not None:
            run.status = RunStatus.FAILED.value
            run.last_error = str(exc)[:4000]
            db.commit()
        fail_job(db, job_id, owner, str(exc), retryable=True)
        db.commit()
        return "retry_later"


def _build_context(db: Session, run: ReconciliationRun, now: datetime) -> EngineContext:
    """Reconstruct the engine context from the run's pinned snapshot.

    Operational bounds (grace period, group limits) come from provider
    configuration first and global settings second — they are operating
    parameters, not matching-rule versions.
    """
    settings = get_settings()
    provider_cfg: dict[str, Any] = {}
    if run.provider_id is not None:
        provider = db.get(Provider, run.provider_id)
        if provider is not None and provider.configuration:
            provider_cfg = provider.configuration

    return EngineContext(
        run_at=now,
        alias_rules=_alias_rules(run.rule_snapshot),
        matching_rules_version=run.matching_rules_version,
        fee_config=parse_fee_config(
            (run.rule_snapshot or {}).get("fee_configuration")
        ),
        settlement_grace_days=int(
            provider_cfg.get(
                "settlement_grace_days", settings.settlement_grace_days
            )
        ),
        fallback_window_days=int(
            provider_cfg.get("fallback_window_days", 3)
        ),
        max_group_size=int(
            provider_cfg.get("max_group_size", settings.max_group_size)
        ),
        max_group_candidates=int(
            provider_cfg.get("max_group_candidates", settings.max_group_candidates)
        ),
    )


def _update_settlement_states(
    db: Session, run: ReconciliationRun, ctx: EngineContext
) -> None:
    """Derive each touched internal transaction's settlement_state.

    Settled totals sum ALL settlement entries for the transaction (prior
    runs count too — a transaction may settle across imports). Expected is
    the gross net of the configured fee, matching the engine's expectation.
    """
    internal_ids = db.scalars(
        select(Transaction.id).where(
            Transaction.import_id == run.internal_import_id,
            Transaction.source == "internal",
            Transaction.is_duplicate.is_(False),
        )
    ).all()
    for txn_id in internal_ids:
        txn = db.get(Transaction, txn_id)
        if txn is None:
            continue
        # Dedupe legs by provider record: a rerun re-evidences the same
        # settlement pair under a new match — same leg, not new money.
        leg_rows = db.execute(
            select(
                TransactionSettlement.provider_transaction_id,
                func.max(TransactionSettlement.settled_amount_minor),
            )
            .where(TransactionSettlement.transaction_id == txn_id)
            .group_by(TransactionSettlement.provider_transaction_id)
        ).all()
        settled = sum(int(amount) for _, amount in leg_rows)
        if settled == 0:
            continue
        expected = txn.amount_minor
        if ctx.fee_config is not None:
            expected = txn.amount_minor - expected_fee(
                txn.amount_minor, ctx.fee_config
            )
        if settled == expected:
            txn.settlement_state = SettlementState.SETTLED.value
        elif settled < expected:
            txn.settlement_state = SettlementState.PARTIALLY_SETTLED.value
        else:
            txn.settlement_state = SettlementState.OVER_SETTLED.value

    # Successful internals that stayed unmatched past the grace window are
    # delayed — evidenced by the MISSING_SETTLEMENT exceptions for this run.
    delayed_ids = db.scalars(
        select(ReconciliationException.internal_transaction_id).where(
            ReconciliationException.reconciliation_run_id == run.id,
            ReconciliationException.exception_type == "missing_settlement",
            ReconciliationException.internal_transaction_id.is_not(None),
        )
    ).all()
    for delayed_id in delayed_ids:
        txn = db.get(Transaction, delayed_id)
        if txn is not None:
            txn.settlement_state = SettlementState.DELAYED.value


def _execute_run(
    db: Session, job: Job, run: ReconciliationRun, owner: str
) -> None:
    run.status = RunStatus.PROCESSING.value
    run.started_at = datetime.now(UTC)
    run.worker_id = owner
    db.flush()

    internal, provider = _load_records(db, run)
    ctx = _build_context(db, run, run.started_at)
    result = run_matching(internal, provider, ctx)

    settled_outcomes = {
        MatchOutcome.EXACT_MATCH.value,
        MatchOutcome.FEE_ADJUSTED_MATCH.value,
        MatchOutcome.GROUP_MATCH.value,
    }
    for decision in result.matches:
        match = ReconciliationMatch(
            organization_id=run.organization_id,
            reconciliation_run_id=run.id,
            match_type=decision.match_type,
            outcome=decision.outcome,
            matching_rule=decision.rule,
            rule_version=decision.rule_version,
            evidence=decision.evidence,
        )
        db.add(match)
        db.flush()
        for txn_id in decision.internal_ids:
            db.add(
                ReconciliationMatchItem(
                    reconciliation_match_id=match.id,
                    transaction_id=txn_id,
                    record_role="internal",
                )
            )
        for txn_id in decision.provider_ids:
            db.add(
                ReconciliationMatchItem(
                    reconciliation_match_id=match.id,
                    transaction_id=txn_id,
                    record_role="provider",
                )
            )
        if decision.outcome in settled_outcomes:
            for leg in decision.settlement_legs:
                db.add(
                    TransactionSettlement(
                        organization_id=run.organization_id,
                        transaction_id=leg.internal_id,
                        provider_transaction_id=leg.provider_id,
                        reconciliation_match_id=match.id,
                        gross_amount_minor=leg.gross_amount_minor,
                        fee_amount_minor=leg.fee_amount_minor,
                        net_amount_minor=leg.net_amount_minor,
                        settled_amount_minor=leg.settled_amount_minor,
                        currency=leg.currency,
                        settlement_date=leg.settlement_date,
                    )
                )

    for draft in result.exceptions:
        db.add(
            ReconciliationException(
                organization_id=run.organization_id,
                reference=next_reference(
                    db, run.organization_id, "exception", "EXC"
                ),
                reconciliation_run_id=run.id,
                exception_type=draft.exception_type,
                status="open",
                severity=draft.severity,
                internal_transaction_id=draft.internal_id,
                provider_transaction_id=draft.provider_id,
                expected_amount_minor=draft.expected_amount_minor,
                observed_amount_minor=draft.observed_amount_minor,
                currency=draft.currency,
                evidence=draft.evidence,
            )
        )

    _update_settlement_states(db, run, ctx)

    run.total_internal_records = len(internal)
    run.total_provider_records = len(provider)
    run.matched_records = len(result.matches)
    run.exception_records = len(result.exceptions)
    run.completed_at = datetime.now(UTC)
    run.status = RunStatus.COMPLETED.value
    # Committed by the caller together with job completion — one transaction.
