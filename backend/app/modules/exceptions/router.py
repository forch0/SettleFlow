"""Exception lifecycle endpoints — org-wide triage workspace."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_roles
from app.modules.exceptions import service
from app.modules.exceptions.models import (
    ExceptionSeverity,
    ExceptionStatus,
    ExceptionType,
)
from app.modules.exceptions.schemas import (
    AssignRequest,
    EventOut,
    ExceptionDetailOut,
    NoteCreate,
    NoteOut,
    ResolutionOut,
    ResolveRequest,
    TransitionRequest,
)
from app.modules.reconciliation.schemas import ExceptionOut
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep

router = APIRouter(prefix="/exceptions", tags=["exceptions"])

DbDep = Annotated[Session, Depends(get_db)]
WriterDep = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.FINANCE_MANAGER, UserRole.ANALYST
        )
    ),
]


@router.get("", response_model=Page[ExceptionOut])
def list_exceptions(
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    status_filter: ExceptionStatus | None = Query(default=None, alias="status"),
    exception_type: ExceptionType | None = Query(default=None),
    severity: ExceptionSeverity | None = Query(default=None),
    assigned_to: uuid.UUID | None = Query(default=None),
    run_id: uuid.UUID | None = Query(default=None),
) -> Page[ExceptionOut]:
    items, total = service.list_exceptions(
        db,
        user.organization_id,
        status=status_filter.value if status_filter else None,
        exception_type=exception_type.value if exception_type else None,
        severity=severity.value if severity else None,
        assigned_to=assigned_to,
        run_id=run_id,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[ExceptionOut.model_validate(e) for e in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{exception_id}", response_model=ExceptionDetailOut)
def get_exception(
    exception_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> ExceptionDetailOut:
    exc = service.get_exception(db, user.organization_id, exception_id)
    resolution = service.get_resolution(db, exc.id)
    return ExceptionDetailOut(
        **ExceptionOut.model_validate(exc).model_dump(),
        resolution=(
            ResolutionOut.model_validate(resolution) if resolution else None
        ),
    )


@router.get("/{exception_id}/events", response_model=list[EventOut])
def list_events(
    exception_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> list[EventOut]:
    exc = service.get_exception(db, user.organization_id, exception_id)
    return [
        EventOut.model_validate(e) for e in service.list_events(db, exc.id)
    ]


@router.get("/{exception_id}/notes", response_model=list[NoteOut])
def list_notes(
    exception_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> list[NoteOut]:
    exc = service.get_exception(db, user.organization_id, exception_id)
    return [NoteOut.model_validate(n) for n in service.list_notes(db, exc.id)]


@router.post("/{exception_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(
    exception_id: uuid.UUID,
    body: NoteCreate,
    db: DbDep,
    user: WriterDep,
) -> NoteOut:
    note = service.add_note(
        db, user, exception_id, body=body.body
    )
    return NoteOut.model_validate(note)


@router.post("/{exception_id}/transition", response_model=ExceptionOut)
def transition_exception(
    exception_id: uuid.UUID,
    body: TransitionRequest,
    db: DbDep,
    user: WriterDep,
) -> ExceptionOut:
    exc = service.transition_exception(
        db, user, exception_id, to_status=body.to_status, reason=body.reason
    )
    return ExceptionOut.model_validate(exc)


@router.post("/{exception_id}/assign", response_model=ExceptionOut)
def assign_exception(
    exception_id: uuid.UUID,
    body: AssignRequest,
    db: DbDep,
    user: WriterDep,
) -> ExceptionOut:
    exc = service.assign_exception(
        db, user, exception_id, assignee_id=body.user_id
    )
    return ExceptionOut.model_validate(exc)


@router.post(
    "/{exception_id}/resolve",
    response_model=ResolutionOut,
    status_code=status.HTTP_201_CREATED,
)
def resolve_exception(
    exception_id: uuid.UUID,
    body: ResolveRequest,
    db: DbDep,
    user: WriterDep,
) -> ResolutionOut:
    resolution = service.resolve_exception(
        db,
        user,
        exception_id,
        outcome=body.outcome,
        category=body.category.value,
        explanation=body.explanation,
        supporting_notes=body.supporting_notes,
        external_reference=body.external_reference,
        evidence=body.evidence,
    )
    return ResolutionOut.model_validate(resolution)
