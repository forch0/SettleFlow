"""Canonical transaction records (spec §6.1).

One table holds both internal and provider records — a single model lets
match items reference either side uniformly. The original imported row is
preserved in ``original_data``; normalized fields live alongside it.

Duplicate identities are *kept* (marked ``is_duplicate`` with a pointer to
the first-seen row) rather than rejected: the reconciliation engine needs
them to raise DUPLICATE_* exceptions with real evidence. Partial unique
indexes enforce that only one non-duplicate row may hold an identity.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class TransactionSource(StrEnum):
    INTERNAL = "internal"
    PROVIDER = "provider"


class SettlementState(StrEnum):
    PENDING = "pending"
    PARTIALLY_SETTLED = "partially_settled"
    SETTLED = "settled"
    DELAYED = "delayed"
    UNDER_INVESTIGATION = "under_investigation"
    REVERSED = "reversed"
    OVER_SETTLED = "over_settled"


# Canonical transaction statuses accepted from source files.
TRANSACTION_STATUSES: tuple[str, ...] = (
    "successful",
    "failed",
    "pending",
    "processing",
    "reversed",
    "refunded",
    "cancelled",
)


class Transaction(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("source IN ('internal', 'provider')", name="source_valid"),
        CheckConstraint(
            "settlement_state IN ('pending', 'partially_settled', 'settled', "
            "'delayed', 'under_investigation', 'reversed', 'over_settled')",
            name="settlement_state_valid",
        ),
        CheckConstraint("amount_minor >= 0", name="amount_nonnegative"),
        # Identity uniqueness applies to the first-seen (non-duplicate) row
        # only; duplicate-marked rows are exempt so evidence is retained.
        Index(
            "uq_transactions_internal_identity",
            "organization_id",
            "normalized_reference",
            unique=True,
            postgresql_where=text("source = 'internal' AND is_duplicate = false"),
        ),
        Index(
            "uq_transactions_provider_identity",
            "organization_id",
            "provider_id",
            "normalized_reference",
            unique=True,
            postgresql_where=text("source = 'provider' AND is_duplicate = false"),
        ),
        Index("ix_transactions_org_normref", "organization_id", "normalized_reference"),
        Index("ix_transactions_org_txndate", "organization_id", "transaction_date"),
        Index("ix_transactions_import_id", "import_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    import_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("imports.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("providers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    source: Mapped[str] = mapped_column(String(16), nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)

    external_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_reference: Mapped[str] = mapped_column(String(255), nullable=False)

    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    gross_amount_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    fee_amount_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    net_amount_minor: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    transaction_status: Mapped[str] = mapped_column(String(32), nullable=False)
    transaction_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    settlement_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    provider_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    settlement_batch_reference: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True
    )

    settlement_state: Mapped[str] = mapped_column(
        String(32), nullable=False, default=SettlementState.PENDING.value
    )

    is_duplicate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="SET NULL"),
        nullable=True,
    )

    original_data: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
