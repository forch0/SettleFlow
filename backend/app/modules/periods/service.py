"""Period lifecycle — create, review, governed close, authorized reopen.

A period's membership is derived: runs and imports created inside
``[starts_at, ends_at)`` belong to it. Closing requires every run terminal
and either no outstanding exceptions or an authorized explicit accept —
each accepted exception gets a resolution record and event so the override
is permanently documented (spec §13).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.counters import next_reference
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.audit import service as audit
from app.modules.exceptions.models import (
    ExceptionEvent,
    ExceptionResolution,
    ExceptionStatus,
    ReconciliationException,
    ResolutionCategory,
)
from app.modules.periods.models import (
    PeriodEvent,
    PeriodStatus,
    ReconciliationPeriod,
)
from app.modules.reconciliation.models import (
    ReconciliationMatch,
    ReconciliationRun,
    RunStatus,
)
from app.modules.settlements.models import TransactionSettlement
from app.modules.users.models import User

_OPEN_STATUSES = (
    ExceptionStatus.OPEN.value,
    ExceptionStatus.INVESTIGATING.value,
    ExceptionStatus.ESCALATED.value,
)

_CLOSABLE_STATUSES = (
    PeriodStatus.OPEN.value,
    PeriodStatus.REVIEW_PENDING.value,
    PeriodStatus.REOPENED.value,
)


def _record_event(
    db: Session,
    period: ReconciliationPeriod,
    user: User,
    event_type: str,
    *,
    reason: str | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(
        PeriodEvent(
            organization_id=period.organization_id,
            period_id=period.id,
            user_id=user.id,
            event_type=event_type,
            reason=reason,
            event_metadata=metadata,
        )
    )


def create_period(
    db: Session,
    user: User,
    *,
    period_name: str,
    starts_at: datetime,
    ends_at: datetime,
) -> ReconciliationPeriod:
    if ends_at <= starts_at:
        raise ValidationError(
            "ends_at must be after starts_at", code="INVALID_PERIOD_RANGE"
        )
    period = ReconciliationPeriod(
        organization_id=user.organization_id,
        reference=next_reference(db, user.organization_id, "period", "PER"),
        period_name=period_name,
        starts_at=starts_at,
        ends_at=ends_at,
        status=PeriodStatus.OPEN.value,
        created_by=user.id,
    )
    db.add(period)
    db.flush()
    _record_event(db, period, user, "created")
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="period.created",
        resource_type="reconciliation_period",
        resource_id=period.id,
        details={"reference": period.reference, "period_name": period_name},
    )
    db.commit()
    return period


def get_period(
    db: Session, organization_id: uuid.UUID, period_id: uuid.UUID
) -> ReconciliationPeriod:
    period = db.scalar(
        select(ReconciliationPeriod).where(
            ReconciliationPeriod.id == period_id,
            ReconciliationPeriod.organization_id == organization_id,
        )
    )
    if period is None:
        raise NotFoundError("Period not found")
    return period


def list_periods(
    db: Session,
    organization_id: uuid.UUID,
    *,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ReconciliationPeriod], int]:
    filters = [ReconciliationPeriod.organization_id == organization_id]
    if status:
        filters.append(ReconciliationPeriod.status == status)
    total = (
        db.scalar(
            select(func.count())
            .select_from(ReconciliationPeriod)
            .where(*filters)
        )
        or 0
    )
    items = list(
        db.scalars(
            select(ReconciliationPeriod)
            .where(*filters)
            .order_by(
                ReconciliationPeriod.starts_at.desc(), ReconciliationPeriod.id
            )
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def list_events(db: Session, period_id: uuid.UUID) -> list[PeriodEvent]:
    return list(
        db.scalars(
            select(PeriodEvent)
            .where(PeriodEvent.period_id == period_id)
            .order_by(PeriodEvent.seq)
        )
    )


def _period_runs(
    db: Session, period: ReconciliationPeriod
) -> list[ReconciliationRun]:
    return list(
        db.scalars(
            select(ReconciliationRun).where(
                ReconciliationRun.organization_id == period.organization_id,
                ReconciliationRun.created_at >= period.starts_at,
                ReconciliationRun.created_at < period.ends_at,
            )
        )
    )


def _period_exceptions(
    db: Session, run_ids: list[uuid.UUID]
) -> list[ReconciliationException]:
    if not run_ids:
        return []
    return list(
        db.scalars(
            select(ReconciliationException).where(
                ReconciliationException.reconciliation_run_id.in_(run_ids)
            )
        )
    )


def start_review(
    db: Session,
    user: User,
    period_id: uuid.UUID,
    *,
    reason: str | None = None,
) -> ReconciliationPeriod:
    """OPEN/REOPENED → REVIEW_PENDING — the 'close review has begun' mark."""
    period = get_period(db, user.organization_id, period_id)
    if period.status not in (
        PeriodStatus.OPEN.value,
        PeriodStatus.REOPENED.value,
    ):
        raise ConflictError(
            f"Period {period.reference} is {period.status}; "
            "only open or reopened periods can enter review",
            code="INVALID_PERIOD_STATE",
        )
    period.status = PeriodStatus.REVIEW_PENDING.value
    _record_event(db, period, user, "review_started", reason=reason)
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="period.review_started",
        resource_type="reconciliation_period",
        resource_id=period.id,
        details={"reference": period.reference},
    )
    db.commit()
    return period


def _accept_outstanding(
    db: Session,
    period: ReconciliationPeriod,
    user: User,
    exceptions: list[ReconciliationException],
    reason: str,
    now: datetime,
) -> None:
    """Bulk-accept outstanding exceptions during a governed close.

    This is an authorized override, not a normal transition — every record
    gets a resolution record and an event documenting the jump.
    """
    for exc in exceptions:
        from_status = exc.status
        exc.status = ExceptionStatus.ACCEPTED.value
        db.add(
            ExceptionResolution(
                organization_id=exc.organization_id,
                exception_id=exc.id,
                category=ResolutionCategory.OTHER.value,
                outcome=ExceptionStatus.ACCEPTED.value,
                explanation=reason,
                resolved_by=user.id,
                resolved_at=now,
            )
        )
        db.add(
            ExceptionEvent(
                organization_id=exc.organization_id,
                exception_id=exc.id,
                event_type="resolution",
                from_status=from_status,
                to_status=ExceptionStatus.ACCEPTED.value,
                actor_user_id=user.id,
                detail=(
                    f"accepted on close of period {period.reference}: {reason[:200]}"
                ),
            )
        )
    _record_event(
        db,
        period,
        user,
        "outstanding_accepted",
        reason=reason,
        metadata={
            "exception_count": len(exceptions),
            "exception_ids": [str(e.id) for e in exceptions],
        },
    )


def _close_summary(
    db: Session,
    runs: list[ReconciliationRun],
    exceptions: list[ReconciliationException],
) -> dict:
    run_ids = [r.id for r in runs]
    settled_amount = 0
    settlement_entries = 0
    if run_ids:
        row = db.execute(
            select(
                func.coalesce(
                    func.sum(TransactionSettlement.settled_amount_minor), 0
                ),
                func.count(),
            )
            .select_from(TransactionSettlement)
            .join(
                ReconciliationMatch,
                TransactionSettlement.reconciliation_match_id
                == ReconciliationMatch.id,
            )
            .where(ReconciliationMatch.reconciliation_run_id.in_(run_ids))
        ).one()
        settled_amount, settlement_entries = int(row[0]), int(row[1])

    by_status: dict[str, int] = {}
    for exc in exceptions:
        by_status[exc.status] = by_status.get(exc.status, 0) + 1

    return {
        "total_runs": len(runs),
        "completed_runs": sum(
            1 for r in runs if r.status == RunStatus.COMPLETED.value
        ),
        "matched_records": sum(r.matched_records for r in runs),
        "exception_records": len(exceptions),
        "exceptions_by_status": by_status,
        "settled_amount_minor": settled_amount,
        "settlement_entries": settlement_entries,
    }


def close_period(
    db: Session,
    user: User,
    period_id: uuid.UUID,
    *,
    accept_outstanding_reason: str | None = None,
) -> ReconciliationPeriod:
    period = get_period(db, user.organization_id, period_id)
    if period.status not in _CLOSABLE_STATUSES:
        raise ConflictError(
            f"Period {period.reference} is {period.status}; "
            "already closed periods must be reopened first",
            code="INVALID_PERIOD_STATE",
        )

    runs = _period_runs(db, period)
    non_terminal = [
        r
        for r in runs
        if r.status
        not in (RunStatus.COMPLETED.value, RunStatus.FAILED.value)
    ]
    if non_terminal:
        raise ConflictError(
            f"Period {period.reference} has {len(non_terminal)} run(s) "
            "still in flight",
            code="PERIOD_RUNS_PENDING",
        )

    run_ids = [r.id for r in runs]
    exceptions = _period_exceptions(db, run_ids)
    outstanding = [e for e in exceptions if e.status in _OPEN_STATUSES]

    now = datetime.now(UTC)
    if outstanding:
        if not accept_outstanding_reason:
            raise ConflictError(
                f"Period {period.reference} has {len(outstanding)} "
                "outstanding exception(s); pass accept_outstanding_reason "
                "to accept them explicitly",
                code="PERIOD_EXCEPTIONS_OUTSTANDING",
            )
        _accept_outstanding(db, period, user, outstanding,
                            accept_outstanding_reason, now)

    period.close_summary = _close_summary(db, runs, exceptions)
    period.status = PeriodStatus.CLOSED.value
    period.closed_by = user.id
    period.closed_at = now
    _record_event(
        db,
        period,
        user,
        "closed",
        metadata={"outstanding_accepted": len(outstanding)},
    )
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="period.closed",
        resource_type="reconciliation_period",
        resource_id=period.id,
        details={
            "reference": period.reference,
            "outstanding_accepted": len(outstanding),
        },
    )
    db.commit()
    return period


def reopen_period(
    db: Session,
    user: User,
    period_id: uuid.UUID,
    *,
    reason: str,
) -> ReconciliationPeriod:
    period = get_period(db, user.organization_id, period_id)
    if period.status != PeriodStatus.CLOSED.value:
        raise ConflictError(
            f"Period {period.reference} is {period.status}; "
            "only closed periods can be reopened",
            code="INVALID_PERIOD_STATE",
        )
    period.status = PeriodStatus.REOPENED.value
    # closed_by/closed_at/close_summary stay — they document the close that
    # was reopened; full history lives in period_events.
    _record_event(db, period, user, "reopened", reason=reason)
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="period.reopened",
        resource_type="reconciliation_period",
        resource_id=period.id,
        details={"reference": period.reference, "reason": reason},
    )
    db.commit()
    return period
