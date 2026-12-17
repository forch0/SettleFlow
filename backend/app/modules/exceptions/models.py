"""Reconciliation exceptions (spec §9, §14).

An exception is a persistent operational record — not a notification. It is
created by a reconciliation run when records can't be cleanly reconciled,
then progresses through the investigation lifecycle — events, notes and
resolution records are append-only companion tables below.

Uniqueness on ``(run, internal txn, provider txn, type)`` — with NULL legs
collapsed — means a retried run can never mint duplicate exceptions.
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
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class ExceptionType(StrEnum):
    MISSING_SETTLEMENT = "missing_settlement"
    UNKNOWN_PROVIDER_TRANSACTION = "unknown_provider_transaction"
    AMOUNT_MISMATCH = "amount_mismatch"
    CURRENCY_MISMATCH = "currency_mismatch"
    DUPLICATE_INTERNAL_RECORD = "duplicate_internal_record"
    DUPLICATE_PROVIDER_RECORD = "duplicate_provider_record"
    FEE_DISCREPANCY = "fee_discrepancy"
    PARTIAL_SETTLEMENT = "partial_settlement"
    DELAYED_SETTLEMENT = "delayed_settlement"
    STATUS_MISMATCH = "status_mismatch"
    POTENTIAL_MATCH = "potential_match"
    AWAITING_SETTLEMENT = "awaiting_settlement"


class ExceptionStatus(StrEnum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    RESOLVED = "resolved"
    ACCEPTED = "accepted"
    ESCALATED = "escalated"


class ExceptionSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ReconciliationException(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "reconciliation_exceptions"
    __table_args__ = (
        CheckConstraint(
            "exception_type IN ('missing_settlement', "
            "'unknown_provider_transaction', 'amount_mismatch', "
            "'currency_mismatch', 'duplicate_internal_record', "
            "'duplicate_provider_record', 'fee_discrepancy', "
            "'partial_settlement', 'delayed_settlement', 'status_mismatch', "
            "'potential_match', 'awaiting_settlement')",
            name="exception_type_valid",
        ),
        CheckConstraint(
            "status IN ('open', 'investigating', 'resolved', 'accepted', "
            "'escalated')",
            name="exception_status_valid",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="exception_severity_valid",
        ),
        # A retried run must not mint the same exception twice; coalesce
        # collapses the nullable legs.
        Index(
            "uq_exceptions_identity",
            "reconciliation_run_id",
            "exception_type",
            text("coalesce(internal_transaction_id::text, '')"),
            text("coalesce(provider_transaction_id::text, '')"),
            unique=True,
        ),
        Index("ix_exceptions_org_status", "organization_id", "status"),
        Index("ix_exceptions_run", "reconciliation_run_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reference: Mapped[str] = mapped_column(String(32), nullable=False)

    reconciliation_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    exception_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ExceptionStatus.OPEN.value, index=True
    )
    severity: Mapped[str] = mapped_column(String(16), nullable=False)

    internal_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )
    provider_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )

    expected_amount_minor: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    observed_amount_minor: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)

    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class ResolutionCategory(StrEnum):
    PROVIDER_SETTLEMENT_DELAY = "provider_settlement_delay"
    PROVIDER_REPORT_CORRECTION = "provider_report_correction"
    INTERNAL_TRANSACTION_CORRECTION = "internal_transaction_correction"
    DUPLICATE_CONFIRMED = "duplicate_confirmed"
    FEE_DISCREPANCY_EXPLAINED = "fee_discrepancy_explained"
    REFUND_TIMING_DIFFERENCE = "refund_timing_difference"
    ACCEPTED_TIMING_DIFFERENCE = "accepted_timing_difference"
    OTHER = "other"


class ExceptionEvent(UUIDPrimaryKey, CreatedAt, Base):
    """Append-only lifecycle event — history can never be erased (spec §9)."""

    __tablename__ = "exception_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('status_change', 'assignment', 'resolution')",
            name="exception_event_type_valid",
        ),
        Index("ix_exception_events_exception", "exception_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exception_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    # Monotonic ordering key — rows written in one transaction share
    # created_at, so history is ordered by seq, not time.
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ExceptionNote(UUIDPrimaryKey, CreatedAt, Base):
    """Append-only analyst note — no update or delete paths exist."""

    __tablename__ = "exception_notes"
    __table_args__ = (Index("ix_exception_notes_exception", "exception_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exception_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), nullable=False
    )
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    body: Mapped[str] = mapped_column(String(2000), nullable=False)


class ExceptionResolution(UUIDPrimaryKey, CreatedAt, Base):
    """The resolution record — who, why, when, and the category (spec §9)."""

    __tablename__ = "exception_resolutions"
    __table_args__ = (
        CheckConstraint(
            "category IN ('provider_settlement_delay', "
            "'provider_report_correction', 'internal_transaction_correction', "
            "'duplicate_confirmed', 'fee_discrepancy_explained', "
            "'refund_timing_difference', 'accepted_timing_difference', "
            "'other')",
            name="resolution_category_valid",
        ),
        CheckConstraint(
            "outcome IN ('resolved', 'accepted')",
            name="resolution_outcome_valid",
        ),
        Index("ix_exception_resolutions_exception", "exception_id", unique=True),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exception_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_exceptions.id", ondelete="CASCADE"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(String(2000), nullable=False)
    supporting_notes: Mapped[str | None] = mapped_column(
        String(2000), nullable=True
    )
    external_reference: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
