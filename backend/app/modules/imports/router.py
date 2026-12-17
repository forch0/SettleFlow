"""Import upload and query endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, require_roles
from app.modules.imports import service
from app.modules.imports.models import ImportStatus, ImportType
from app.modules.imports.schemas import (
    ImportErrorOut,
    ImportOut,
    TransactionOut,
    UploadResponse,
)
from app.modules.users.models import User, UserRole
from app.shared.pagination import Page, PageParamsDep
from app.workers.dispatch import dispatch_job

router = APIRouter(prefix="/imports", tags=["imports"])

DbDep = Annotated[Session, Depends(get_db)]
# Write roles: everyone except auditors (read-only per spec §17).
WriterDep = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.ADMINISTRATOR, UserRole.FINANCE_MANAGER, UserRole.ANALYST
        )
    ),
]


@router.post(
    "/internal", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED
)
def upload_internal(
    db: DbDep,
    user: WriterDep,
    file: Annotated[UploadFile, File()],
    idempotency_key: Annotated[str | None, Header()] = None,
) -> UploadResponse:
    imp, deduplicated = service.accept_upload(
        db,
        user,
        import_type=ImportType.INTERNAL,
        filename=file.filename or "upload.csv",
        stream=file.file,
        provider=None,
        idempotency_key=idempotency_key,
    )
    if not deduplicated:
        dispatch_job(db, "import.process", str(imp.id))
    return UploadResponse(import_=ImportOut.model_validate(imp), deduplicated=deduplicated)


@router.post(
    "/provider", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED
)
def upload_provider(
    db: DbDep,
    user: WriterDep,
    file: Annotated[UploadFile, File()],
    provider_id: Annotated[uuid.UUID, Form()],
    idempotency_key: Annotated[str | None, Header()] = None,
) -> UploadResponse:
    provider = service.resolve_provider(db, user.organization_id, provider_id)
    imp, deduplicated = service.accept_upload(
        db,
        user,
        import_type=ImportType.PROVIDER,
        filename=file.filename or "upload.csv",
        stream=file.file,
        provider=provider,
        idempotency_key=idempotency_key,
    )
    if not deduplicated:
        dispatch_job(db, "import.process", str(imp.id))
    return UploadResponse(import_=ImportOut.model_validate(imp), deduplicated=deduplicated)


@router.get("", response_model=Page[ImportOut])
def list_imports(
    db: DbDep,
    user: CurrentUser,
    params: PageParamsDep,
    import_type: ImportType | None = Query(default=None),
    status_filter: ImportStatus | None = Query(default=None, alias="status"),
    provider_id: uuid.UUID | None = Query(default=None),
) -> Page[ImportOut]:
    items, total = service.list_imports(
        db,
        user.organization_id,
        import_type=import_type.value if import_type else None,
        status=status_filter.value if status_filter else None,
        provider_id=provider_id,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[ImportOut.model_validate(i) for i in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{import_id}", response_model=ImportOut)
def get_import(import_id: uuid.UUID, db: DbDep, user: CurrentUser) -> ImportOut:
    return ImportOut.model_validate(
        service.get_import(db, user.organization_id, import_id)
    )


@router.get("/{import_id}/errors", response_model=Page[ImportErrorOut])
def list_errors(
    import_id: uuid.UUID, db: DbDep, user: CurrentUser, params: PageParamsDep
) -> Page[ImportErrorOut]:
    items, total = service.list_import_errors(
        db,
        user.organization_id,
        import_id,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[ImportErrorOut.model_validate(e) for e in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )


@router.get("/{import_id}/records", response_model=Page[TransactionOut])
def list_records(
    import_id: uuid.UUID, db: DbDep, user: CurrentUser, params: PageParamsDep
) -> Page[TransactionOut]:
    items, total = service.list_import_records(
        db,
        user.organization_id,
        import_id,
        offset=params.offset,
        limit=params.page_size,
    )
    return Page(
        items=[TransactionOut.model_validate(t) for t in items],
        total=total,
        page=params.page,
        page_size=params.page_size,
    )
