"""Settlement entries (spec §8, §14).

Each row records financial evidence of one provider record (part-)settling
one internal transaction. ``transactions.settlement_state`` is *derived*
from the sum of these entries — never asserted. The unique
(provider txn, txn) pair prevents the same settlement evidence being
counted twice, while still allowing many entries per transaction for
partial settlements.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)

# NOTE: uniqueness is scoped to the match, not the raw pair — a rerun of the
# same imports legitimately re-evidences the same settlement leg under a new
# match row. Settlement-state derivation dedupes by provider_transaction_id.
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class TransactionSettlement(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "transaction_settlements"
    __table_args__ = (
        CheckConstraint("settled_amount_minor > 0", name="settled_positive"),
        UniqueConstraint(
            "reconciliation_match_id",
            "provider_transaction_id",
            "transaction_id",
            name="uq_settlements_match_pair",
        ),
        Index("ix_settlements_txn", "transaction_id"),
        Index("ix_settlements_org", "organization_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
    )
    reconciliation_match_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_matches.id", ondelete="SET NULL"),
        nullable=True,
    )

    gross_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    fee_amount_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )
    net_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled_amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    settlement_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
