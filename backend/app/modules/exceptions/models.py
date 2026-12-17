"""Reconciliation exceptions (spec §9, §14).

An exception is a persistent operational record — not a notification. It is
created by a reconciliation run when records can't be cleanly reconciled,
then progresses through the investigation lifecycle (Phase 5 adds notes,
assignment, and resolution records).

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
