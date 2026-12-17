"""Reporting endpoints — read-only operational rollups (spec §15)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser
from app.modules.reporting import service

router = APIRouter(prefix="/reports", tags=["reports"])

DbDep = Annotated[Session, Depends(get_db)]


@router.get("/overview")
def overview(db: DbDep, user: CurrentUser) -> dict[str, Any]:
    return service.overview(db, user.organization_id)


@router.get("/reconciliation")
def reconciliation(db: DbDep, user: CurrentUser) -> dict[str, Any]:
    return service.reconciliation_report(db, user.organization_id)


@router.get("/exceptions")
def exceptions(db: DbDep, user: CurrentUser) -> dict[str, Any]:
    return service.exceptions_report(db, user.organization_id)


@router.get("/settlements")
def settlements(db: DbDep, user: CurrentUser) -> dict[str, Any]:
    return service.settlements_report(db, user.organization_id)
