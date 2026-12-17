"""Reconciliation run endpoints — lifecycle plus result inspection."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_roles
from app.modules.exceptions.models import ExceptionStatus, ExceptionType
from app.modules.reconciliation import service
from app.modules.reconciliation.models import MatchOutcome, RunStatus
from app.modules.reconciliation.schemas import (
    ExceptionOut,
    MatchOut,
    RunCreate,
    RunCreateResponse,
    RunOut,
    RunSummaryOut,
)
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep
from app.workers.dispatch import dispatch_job

router = APIRouter(prefix="/reconciliation-runs", tags=["reconciliation"])

DbDep = Annotated[Session, Depends(get_db)]
WriterDep = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.FINANCE_MANAGER, UserRole.ANALYST
        )
    ),
]


@router.post(
    "", response_model=RunCreateResponse, status_code=status.HTTP_202_ACCEPTED
)
def create_run(
    body: RunCreate,
    db: DbDep,
    user: WriterDep,
    idempotency_key: Annotated[str | None, Header()] = None,
) -> RunCreateResponse:
    run, deduplicated = service.create_run(
        db,
        user,
        internal_import_id=body.internal_import_id,
        provider_import_id=body.provider_import_id,
        idempotency_key=idempotency_key,
    )
    if not deduplicated:
        dispatch_job(db, "reconciliation.execute", str(run.id))
    return RunCreateResponse(run=RunOut.model_validate(run), deduplicated=deduplicated)


@router.get("", response_model=Page[RunOut])
def list_runs(
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    status_filter: RunStatus | None = Query(default=None, alias="status"),
) -> Page[RunOut]:
    items, total = service.list_runs(
        db,
        user.organization_id,
        status=status_filter.value if status_filter else None,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[RunOut.model_validate(r) for r in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{run_id}", response_model=RunOut)
def get_run(run_id: uuid.UUID, db: DbDep, user: CurrentUser) -> RunOut:
    return RunOut.model_validate(service.get_run(db, user.organization_id, run_id))


@router.get("/{run_id}/summary", response_model=RunSummaryOut)
def get_run_summary(
    run_id: uuid.UUID, db: DbDep, user: CurrentUser
) -> RunSummaryOut:
    return RunSummaryOut(**service.run_summary(db, user.organization_id, run_id))


@router.get("/{run_id}/matches", response_model=Page[MatchOut])
def list_matches(
    run_id: uuid.UUID,
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    outcome: MatchOutcome | None = Query(default=None),
) -> Page[MatchOut]:
    items, total = service.list_matches(
        db,
        user.organization_id,
        run_id,
        outcome=outcome.value if outcome else None,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[MatchOut.model_validate(m) for m in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{run_id}/exceptions", response_model=Page[ExceptionOut])
def list_exceptions(
    run_id: uuid.UUID,
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    exception_type: ExceptionType | None = Query(default=None),
    status_filter: ExceptionStatus | None = Query(default=None, alias="status"),
) -> Page[ExceptionOut]:
    items, total = service.list_run_exceptions(
        db,
        user.organization_id,
        run_id,
        exception_type=exception_type.value if exception_type else None,
        status=status_filter.value if status_filter else None,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[ExceptionOut.model_validate(e) for e in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.post("/{run_id}/retry", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
def retry_run(run_id: uuid.UUID, db: DbDep, user: WriterDep) -> RunOut:
    run = service.retry_run(db, user, run_id)
    dispatch_job(db, "reconciliation.execute", str(run.id))
    return RunOut.model_validate(run)


@router.post("/{run_id}/rerun", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED)
def rerun_run(run_id: uuid.UUID, db: DbDep, user: WriterDep) -> RunOut:
    """Re-run the same imports — new run id, original run untouched."""
    run = service.rerun_run(db, user, run_id)
    dispatch_job(db, "reconciliation.execute", str(run.id))
    return RunOut.model_validate(run)
