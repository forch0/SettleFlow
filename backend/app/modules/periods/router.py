"""Period endpoints — governed close/reopen over a settlement window."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_roles
from app.modules.periods import service
from app.modules.periods.models import PeriodStatus
from app.modules.periods.schemas import (
    CloseRequest,
    PeriodCreate,
    PeriodEventOut,
    PeriodOut,
    ReopenRequest,
    ReviewRequest,
)
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep

router = APIRouter(prefix="/periods", tags=["periods"])

DbDep = Annotated[Session, Depends(get_db)]
WriterDep = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.FINANCE_MANAGER, UserRole.ANALYST
        )
    ),
]
# Close/reopen are governed operations — analysts triage but cannot govern.
GovernDep = Annotated[
    User,
    Depends(require_roles(UserRole.ADMINISTRATOR, UserRole.FINANCE_MANAGER)),
]


@router.post("", response_model=PeriodOut, status_code=status.HTTP_201_CREATED)
def create_period(
    body: PeriodCreate, db: DbDep, user: WriterDep
) -> PeriodOut:
    period = service.create_period(
        db,
        user,
        period_name=body.period_name,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
    )
    return PeriodOut.model_validate(period)


@router.get("", response_model=Page[PeriodOut])
def list_periods(
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    status_filter: PeriodStatus | None = Query(default=None, alias="status"),
) -> Page[PeriodOut]:
    items, total = service.list_periods(
        db,
        user.organization_id,
        status=status_filter.value if status_filter else None,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[PeriodOut.model_validate(p) for p in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{period_id}", response_model=PeriodOut)
def get_period(
    period_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> PeriodOut:
    return PeriodOut.model_validate(
        service.get_period(db, user.organization_id, period_id)
    )


@router.get("/{period_id}/events", response_model=list[PeriodEventOut])
def list_events(
    period_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> list[PeriodEventOut]:
    period = service.get_period(db, user.organization_id, period_id)
    return [
        PeriodEventOut.model_validate(e)
        for e in service.list_events(db, period.id)
    ]


@router.post("/{period_id}/review", response_model=PeriodOut)
def start_review(
    period_id: uuid.UUID, body: ReviewRequest, db: DbDep, user: WriterDep
) -> PeriodOut:
    period = service.start_review(
        db, user, period_id, reason=body.reason
    )
    return PeriodOut.model_validate(period)


@router.post("/{period_id}/close", response_model=PeriodOut)
def close_period(
    period_id: uuid.UUID, body: CloseRequest, db: DbDep, user: GovernDep
) -> PeriodOut:
    period = service.close_period(
        db,
        user,
        period_id,
        accept_outstanding_reason=body.accept_outstanding_reason,
    )
    return PeriodOut.model_validate(period)


@router.post("/{period_id}/reopen", response_model=PeriodOut)
def reopen_period(
    period_id: uuid.UUID, body: ReopenRequest, db: DbDep, user: GovernDep
) -> PeriodOut:
    period = service.reopen_period(db, user, period_id, reason=body.reason)
    return PeriodOut.model_validate(period)
