"""Provider configuration.

``provider_rule_versions`` carries the column-mapping and fee configuration
for a provider at a point in time. Imports and reconciliation runs pin a
specific version so historical results stay reproducible when configuration
changes (spec §12).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAt, UpdatedAt, UUIDPrimaryKey


class Provider(UUIDPrimaryKey, CreatedAt, UpdatedAt, Base):
    __tablename__ = "providers"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "provider_code", name="uq_providers_org_code"
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    provider_code: Mapped[str] = mapped_column(String(64), nullable=False)
    configuration: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    rule_versions: Mapped[list["ProviderRuleVersion"]] = relationship(
        back_populates="provider", cascade="all, delete-orphan"
    )


class ProviderRuleVersion(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "provider_rule_versions"
    __table_args__ = (
        UniqueConstraint("provider_id", "version", name="uq_prv_provider_version"),
        CheckConstraint("version > 0", name="version_positive"),
    )

    provider_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("providers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Column mapping: canonical field -> source column name, plus optional
    # reference transforms and a status translation map.
    mapping_configuration: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    # Fee rules: type, params, bounds, rounding — evaluated in Phase 4.
    fee_configuration: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )

    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    provider: Mapped[Provider] = relationship(back_populates="rule_versions")
