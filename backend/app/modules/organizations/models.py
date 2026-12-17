"""Organization-owned tenancy tables."""

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAt, UUIDPrimaryKey

if TYPE_CHECKING:
    from app.modules.users.models import User


class Organization(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200), nullable=False)

    users: Mapped[list["User"]] = relationship(back_populates="organization")


class OrgCounter(Base):
    """Per-organization sequential counters for human-readable references.

    ``kind`` selects the sequence (``"import"``, ``"run"``, ``"exception"``, …)
    and ``value`` is atomically incremented by ``app.core.counters``.
    """

    __tablename__ = "org_counters"

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
