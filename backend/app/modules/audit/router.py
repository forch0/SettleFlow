"""Audit log read endpoints — administrators and auditors only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_roles
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep

router = APIRouter(prefix="/audit-logs", tags=["audit"])

DbDep = Annotated[Session, Depends(get_db)]
ReaderDep = Annotated[
    User, Depends(require_roles(UserRole.ADMINISTRATOR, UserRole.AUDITOR))
]


@router.get("", response_model=Page[AuditLogOut])
def list_audit_logs(
    db: DbDep,
    user: ReaderDep,
    params: PageParamsDep,
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
) -> Page[AuditLogOut]:
    items, total = service.list_events(
        db,
        user.organization_id,
        action=action,
        resource_type=resource_type,
        user_id=user_id,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[AuditLogOut.model_validate(e) for e in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )
