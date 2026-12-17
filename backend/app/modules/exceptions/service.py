"""Exception lifecycle — validated state machine over append-only history.

OPEN -> INVESTIGATING -> {RESOLVED, ACCEPTED, ESCALATED}, plus
ESCALATED -> INVESTIGATING. Terminal statuses are only reachable through
``resolve_exception`` so a resolution record always accompanies them.
Every mutation appends an ``exception_events`` row and an audit entry in
the same transaction — status changes can never erase history (spec §9).
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.audit import service as audit
from app.modules.exceptions.models import (
    ExceptionEvent,
    ExceptionNote,
    ExceptionResolution,
    ExceptionStatus,
    ReconciliationException,
)
from app.modules.users.models import User

_TRANSITIONS: dict[str, frozenset[str]] = {
    ExceptionStatus.OPEN.value: frozenset({ExceptionStatus.INVESTIGATING.value}),
    ExceptionStatus.INVESTIGATING.value: frozenset(
        {
            ExceptionStatus.RESOLVED.value,
            ExceptionStatus.ACCEPTED.value,
            ExceptionStatus.ESCALATED.value,
        }
    ),
    ExceptionStatus.ESCALATED.value: frozenset(
        {ExceptionStatus.INVESTIGATING.value}
    ),
    ExceptionStatus.RESOLVED.value: frozenset(),
    ExceptionStatus.ACCEPTED.value: frozenset(),
}


def get_exception(
    db: Session, organization_id: uuid.UUID, exception_id: uuid.UUID
) -> ReconciliationException:
    exc = db.scalar(
        select(ReconciliationException).where(
            ReconciliationException.id == exception_id,
            ReconciliationException.organization_id == organization_id,
        )
    )
    if exc is None:
        raise NotFoundError("Exception not found")
    return exc


def list_exceptions(
    db: Session,
    organization_id: uuid.UUID,
    *,
    status: str | None = None,
    exception_type: str | None = None,
    severity: str | None = None,
    assigned_to: uuid.UUID | None = None,
    run_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ReconciliationException], int]:
    filters = [ReconciliationException.organization_id == organization_id]
    if status:
        filters.append(ReconciliationException.status == status)
    if exception_type:
        filters.append(ReconciliationException.exception_type == exception_type)
    if severity:
        filters.append(ReconciliationException.severity == severity)
    if assigned_to:
        filters.append(ReconciliationException.assigned_to == assigned_to)
    if run_id:
        filters.append(ReconciliationException.reconciliation_run_id == run_id)
    total = (
        db.scalar(
            select(func.count())
            .select_from(ReconciliationException)
            .where(*filters)
        )
        or 0
    )
    items = list(
        db.scalars(
            select(ReconciliationException)
            .where(*filters)
            .order_by(
                ReconciliationException.created_at.desc(),
                ReconciliationException.id,
            )
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_resolution(
    db: Session, exception_id: uuid.UUID
) -> ExceptionResolution | None:
    return db.scalar(
        select(ExceptionResolution).where(
            ExceptionResolution.exception_id == exception_id
        )
    )


def list_events(db: Session, exception_id: uuid.UUID) -> list[ExceptionEvent]:
    return list(
        db.scalars(
            select(ExceptionEvent)
            .where(ExceptionEvent.exception_id == exception_id)
            .order_by(ExceptionEvent.seq)
        )
    )


def list_notes(db: Session, exception_id: uuid.UUID) -> list[ExceptionNote]:
    return list(
        db.scalars(
            select(ExceptionNote)
            .where(ExceptionNote.exception_id == exception_id)
            .order_by(ExceptionNote.seq)
        )
    )


def _record_event(
    db: Session,
    exc: ReconciliationException,
    actor: User,
    event_type: str,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    detail: str | None = None,
) -> None:
    db.add(
        ExceptionEvent(
            organization_id=exc.organization_id,
            exception_id=exc.id,
            event_type=event_type,
            from_status=from_status,
            to_status=to_status,
            actor_user_id=actor.id,
            detail=detail,
        )
    )


def _check_transition(exc: ReconciliationException, to_status: str) -> None:
    allowed = _TRANSITIONS.get(exc.status, frozenset())
    if to_status not in allowed:
        raise ConflictError(
            f"Cannot transition exception {exc.reference} from "
            f"'{exc.status}' to '{to_status}'",
            code="INVALID_TRANSITION",
        )


def transition_exception(
    db: Session,
    user: User,
    exception_id: uuid.UUID,
    *,
    to_status: str,
    reason: str | None = None,
) -> ReconciliationException:
    """Non-terminal transition (investigating / escalated)."""
    exc = get_exception(db, user.organization_id, exception_id)
    _check_transition(exc, to_status)
    if to_status in (
        ExceptionStatus.RESOLVED.value,
        ExceptionStatus.ACCEPTED.value,
    ):
        raise ValidationError(
            "Terminal statuses require a resolution record; "
            "use the resolve endpoint",
            code="RESOLUTION_REQUIRED",
        )
    from_status = exc.status
    exc.status = to_status
    _record_event(
        db,
        exc,
        user,
        "status_change",
        from_status=from_status,
        to_status=to_status,
        detail=reason,
    )
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="exception.transitioned",
        resource_type="reconciliation_exception",
        resource_id=exc.id,
        details={
            "reference": exc.reference,
            "from_status": from_status,
            "to_status": to_status,
        },
    )
    db.commit()
    return exc


def assign_exception(
    db: Session,
    user: User,
    exception_id: uuid.UUID,
    *,
    assignee_id: uuid.UUID,
) -> ReconciliationException:
    exc = get_exception(db, user.organization_id, exception_id)
    assignee = db.scalar(
        select(User).where(
            User.id == assignee_id,
            User.organization_id == user.organization_id,
            User.is_active.is_(True),
        )
    )
    if assignee is None:
        raise NotFoundError("Assignee not found in this organization")
    exc.assigned_to = assignee.id
    _record_event(
        db,
        exc,
        user,
        "assignment",
        detail=f"assigned to {assignee.email}",
    )
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="exception.assigned",
        resource_type="reconciliation_exception",
        resource_id=exc.id,
        details={
            "reference": exc.reference,
            "assignee_id": str(assignee.id),
        },
    )
    db.commit()
    return exc


def add_note(
    db: Session,
    user: User,
    exception_id: uuid.UUID,
    *,
    body: str,
) -> ExceptionNote:
    exc = get_exception(db, user.organization_id, exception_id)
    note = ExceptionNote(
        organization_id=exc.organization_id,
        exception_id=exc.id,
        author_user_id=user.id,
        body=body,
    )
    db.add(note)
    db.commit()
    return note


def resolve_exception(
    db: Session,
    user: User,
    exception_id: uuid.UUID,
    *,
    outcome: str,
    category: str,
    explanation: str,
    supporting_notes: str | None = None,
    external_reference: str | None = None,
    evidence: dict | None = None,
) -> ExceptionResolution:
    """Terminal transition — always writes a resolution record."""
    exc = get_exception(db, user.organization_id, exception_id)
    _check_transition(exc, outcome)
    if get_resolution(db, exc.id) is not None:
        raise ConflictError(
            f"Exception {exc.reference} already has a resolution record",
            code="ALREADY_RESOLVED",
        )

    resolution = ExceptionResolution(
        organization_id=exc.organization_id,
        exception_id=exc.id,
        category=category,
        outcome=outcome,
        explanation=explanation,
        supporting_notes=supporting_notes,
        external_reference=external_reference,
        evidence=evidence,
        resolved_by=user.id,
        resolved_at=datetime.now(UTC),
    )
    db.add(resolution)
    from_status = exc.status
    exc.status = outcome
    _record_event(
        db,
        exc,
        user,
        "resolution",
        from_status=from_status,
        to_status=outcome,
        detail=f"{category}: {explanation[:200]}",
    )
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="exception.resolved",
        resource_type="reconciliation_exception",
        resource_id=exc.id,
        details={
            "reference": exc.reference,
            "outcome": outcome,
            "category": category,
        },
    )
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        raise ConflictError(
            f"Exception {exc.reference} already has a resolution record",
            code="ALREADY_RESOLVED",
        ) from e
    return resolution
