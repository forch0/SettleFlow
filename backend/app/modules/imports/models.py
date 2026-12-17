"""Import jobs and per-row validation errors.

An ``imports`` row is created when a file is accepted (before processing) and
transitions through ``pending → processing → completed | completed_with_errors
| failed``. Re-uploading the identical file is a no-op: the unique index on
(organization, file hash, type, provider) returns the original import.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class ImportType(StrEnum):
    INTERNAL = "internal"
    PROVIDER = "provider"


class ImportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


class Import(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "imports"
    __table_args__ = (
        CheckConstraint(
            "import_type IN ('internal', 'provider')", name="import_type_valid"
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', "
            "'completed_with_errors', 'failed')",
            name="status_valid",
        ),
        # Same file bytes + same purpose + same provider = same import.
        # coalesce(provider_id) collapses NULL for internal imports.
        Index(
            "uq_imports_dedupe",
            "organization_id",
            "file_hash",
            "import_type",
            text("coalesce(provider_id::text, '')"),
            unique=True,
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("providers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    reference: Mapped[str] = mapped_column(String(32), nullable=False)
    import_type: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ImportStatus.PENDING.value, index=True
    )

    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)

    # Version of the provider mapping that parsed this file — pinned at
    # upload time so a later config change can't rewrite history.
    provider_rule_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("provider_rule_versions.id", ondelete="SET NULL"),
        nullable=True,
    )

    total_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accepted_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    row_limit_hit: Mapped[bool] = mapped_column(nullable=False, default=False)

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ImportRowError(UUIDPrimaryKey, CreatedAt, Base):
    """A rejected row: position, machine-readable code, and the raw data."""

    __tablename__ = "import_errors"
    __table_args__ = (Index("ix_import_errors_import_id", "import_id"),)

    import_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("imports.id", ondelete="CASCADE"),
        nullable=False,
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    error_code: Mapped[str] = mapped_column(String(64), nullable=False)
    error_message: Mapped[str] = mapped_column(Text, nullable=False)
    original_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
