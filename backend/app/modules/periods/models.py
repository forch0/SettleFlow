"""Reconciliation periods (spec §13, §14).

A period is a settlement window ``[starts_at, ends_at)`` — imports and runs
created inside the window belong to it. Closing requires all runs terminal
and either zero outstanding exceptions or an authorized explicit accept
with reason; the summary is snapshotted onto the row at close so history
doesn't drift. ``period_events`` is the append-only lifecycle log.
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
    Identity,
    Index,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class PeriodStatus(StrEnum):
    OPEN = "open"
    REVIEW_PENDING = "review_pending"
    CLOSED = "closed"
    REOPENED = "reopened"


class ReconciliationPeriod(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "reconciliation_periods"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="period_range_valid"),
        CheckConstraint(
            "status IN ('open', 'review_pending', 'closed', 'reopened')",
            name="period_status_valid",
        ),
        Index("ix_periods_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reference: Mapped[str] = mapped_column(String(32), nullable=False)
    period_name: Mapped[str] = mapped_column(String(200), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ends_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PeriodStatus.OPEN.value
    )
    # Frozen at close: matched/exception/settlement totals — never recomputed.
    close_summary: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
    closed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class PeriodEvent(UUIDPrimaryKey, CreatedAt, Base):
    """Append-only period lifecycle log — opened, reviewed, closed, reopened."""

    __tablename__ = "period_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created', 'review_started', 'closed', "
            "'reopened', 'outstanding_accepted')",
            name="period_event_type_valid",
        ),
        Index("ix_period_events_period", "period_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_periods.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Rows written in one transaction share created_at — order by seq.
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    event_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        "metadata", JSONB, nullable=True
    )
