"""Import upload and query service logic."""

import uuid
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.counters import next_reference
from app.core.exceptions import NotFoundError, ValidationError
from app.modules.audit import service as audit
from app.modules.imports.models import Import, ImportRowError, ImportStatus, ImportType
from app.modules.imports.storage import FileStore, validate_extension
from app.modules.providers.models import Provider
from app.modules.providers.service import active_rule_version, get_provider
from app.modules.transactions.models import Transaction
from app.modules.users.models import User
from app.workers.models import Job


def _dedupe_lookup(
    db: Session,
    organization_id: uuid.UUID,
    file_hash: str,
    import_type: str,
    provider_id: uuid.UUID | None,
) -> Import | None:
    conditions = [
        Import.organization_id == organization_id,
        Import.file_hash == file_hash,
        Import.import_type == import_type,
    ]
    if provider_id is None:
        conditions.append(Import.provider_id.is_(None))
    else:
        conditions.append(Import.provider_id == provider_id)
    return db.scalar(select(Import).where(*conditions).limit(1))


def accept_upload(
    db: Session,
    user: User,
    *,
    import_type: ImportType,
    filename: str,
    stream: BinaryIO,
    provider: Provider | None,
    idempotency_key: str | None,
) -> tuple[Import, bool]:
    """Store the file, dedupe, create the import row + processing job.

    Returns ``(import, deduplicated)`` — ``deduplicated=True`` means the same
    file was already imported and the existing import is returned untouched.
    """
    settings = get_settings()
    suffix = validate_extension(filename)

    rule_version = None
    if import_type == ImportType.PROVIDER:
        if provider is None:
            raise ValidationError(
                "provider_id is required for provider imports", code="PROVIDER_REQUIRED"
            )
        rule_version = active_rule_version(db, provider.id)
        if rule_version is None:
            raise ValidationError(
                "Provider has no active rule version; configure a mapping first",
                code="NO_ACTIVE_MAPPING",
            )

    store = FileStore()
    rel_path, file_hash, size = store.save_stream(
        user.organization_id, stream, max_bytes=settings.max_upload_bytes
    )

    existing = _dedupe_lookup(
        db, user.organization_id, file_hash, import_type.value, provider.id if provider else None
    )
    if existing is not None:
        return existing, True

    imp = Import(
        organization_id=user.organization_id,
        provider_id=provider.id if provider else None,
        provider_rule_version_id=rule_version.id if rule_version else None,
        reference=next_reference(db, user.organization_id, "import", "IMP"),
        import_type=import_type.value,
        status=ImportStatus.PENDING.value,
        original_filename=filename,
        file_hash=file_hash,
        file_size_bytes=size,
        storage_path=rel_path,
        idempotency_key=idempotency_key,
        created_by=user.id,
    )
    db.add(imp)
    db.flush()

    job = Job(
        organization_id=user.organization_id,
        kind="import.process",
        payload={"import_id": str(imp.id), "file_extension": suffix},
        resource_type="import",
        resource_id=str(imp.id),
    )
    db.add(job)
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="import.created",
        resource_type="import",
        resource_id=imp.id,
        details={
            "reference": imp.reference,
            "filename": filename,
            "file_hash": file_hash,
            "file_size_bytes": size,
        },
    )
    db.commit()
    return imp, False


def list_imports(
    db: Session,
    organization_id: uuid.UUID,
    *,
    import_type: str | None = None,
    status: str | None = None,
    provider_id: uuid.UUID | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[Import], int]:
    filters = [Import.organization_id == organization_id]
    if import_type:
        filters.append(Import.import_type == import_type)
    if status:
        filters.append(Import.status == status)
    if provider_id:
        filters.append(Import.provider_id == provider_id)

    total = db.scalar(select(func.count()).select_from(Import).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Import)
            .where(*filters)
            .order_by(Import.created_at.desc(), Import.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def get_import(db: Session, organization_id: uuid.UUID, import_id: uuid.UUID) -> Import:
    imp = db.scalar(
        select(Import).where(
            Import.id == import_id, Import.organization_id == organization_id
        )
    )
    if imp is None:
        raise NotFoundError("Import not found")
    return imp


def list_import_errors(
    db: Session,
    organization_id: uuid.UUID,
    import_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ImportRowError], int]:
    imp = get_import(db, organization_id, import_id)
    filters = [ImportRowError.import_id == imp.id]
    total = (
        db.scalar(select(func.count()).select_from(ImportRowError).where(*filters)) or 0
    )
    items = list(
        db.scalars(
            select(ImportRowError)
            .where(*filters)
            .order_by(ImportRowError.row_number, ImportRowError.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def list_import_records(
    db: Session,
    organization_id: uuid.UUID,
    import_id: uuid.UUID,
    *,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[Transaction], int]:
    imp = get_import(db, organization_id, import_id)
    filters = [Transaction.import_id == imp.id]
    total = db.scalar(select(func.count()).select_from(Transaction).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Transaction)
            .where(*filters)
            .order_by(Transaction.row_number, Transaction.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def resolve_provider(
    db: Session, organization_id: uuid.UUID, provider_id: uuid.UUID
) -> Provider:
    """Provider scoped to the caller's org — 404s on foreign ids."""
    return get_provider(db, organization_id, provider_id)
