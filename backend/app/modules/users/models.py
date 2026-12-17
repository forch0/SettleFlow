"""User accounts.

Roles mirror spec §17. ``role`` is stored as TEXT + CHECK (plan D-5) so enum
changes never require enum-type migrations.
"""

import uuid
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAt, UUIDPrimaryKey

if TYPE_CHECKING:
    from app.modules.organizations.models import Organization


class UserRole(StrEnum):
    ADMINISTRATOR = "administrator"
    FINANCE_MANAGER = "finance_manager"
    ANALYST = "analyst"
    AUDITOR = "auditor"


ROLES: tuple[str, ...] = tuple(r.value for r in UserRole)


class User(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('administrator', 'finance_manager', 'analyst', 'auditor')",
            name="role_valid",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Email is globally unique so login does not require an org identifier.
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    organization: Mapped["Organization"] = relationship(back_populates="users")
