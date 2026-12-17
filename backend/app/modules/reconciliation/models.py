"""Reconciliation runs and matches (spec §14).

A run pairs one internal import with one provider import and executes
asynchronously via the ``jobs`` claim protocol. Matching-rule versions are
pinned and snapshotted onto the run at creation — a later config change can
never rewrite a completed run's basis.

A ``reconciliation_matches`` row is one matching *decision*; its
``reconciliation_match_items`` reference the participating transactions,
which is what makes one-to-many and many-to-one matches expressible.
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, CreatedAt, UUIDPrimaryKey


class RunStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class MatchType(StrEnum):
    ONE_TO_ONE = "one_to_one"
    ONE_TO_MANY = "one_to_many"
    MANY_TO_ONE = "many_to_one"


class MatchOutcome(StrEnum):
    EXACT_MATCH = "exact_match"
    GROUP_MATCH = "group_match"
    FEE_ADJUSTED_MATCH = "fee_adjusted_match"
    PARTIAL_MATCH = "partial_match"
    POTENTIAL_MATCH = "potential_match"
    MISMATCH = "mismatch"


class MatchItemRole(StrEnum):
    INTERNAL = "internal"
    PROVIDER = "provider"


class ReconciliationRun(UUIDPrimaryKey, CreatedAt, Base):
    __tablename__ = "reconciliation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="run_status_valid",
        ),
        # An Idempotency-Key replay returns the original run.
        Index(
            "uq_runs_idempotency",
            "organization_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index("ix_runs_org_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reference: Mapped[str] = mapped_column(String(32), nullable=False)

    internal_import_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("imports.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider_import_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("imports.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("providers.id", ondelete="SET NULL"),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=RunStatus.PENDING.value, index=True
    )

    # Version pinning — the deterministic engine's contract with history.
    normalization_version: Mapped[str] = mapped_column(String(32), nullable=False)
    matching_rules_version: Mapped[str] = mapped_column(String(64), nullable=False)
    fee_rules_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    rule_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    total_internal_records: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    total_provider_records: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    matched_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    exception_records: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class ReconciliationMatch(UUIDPrimaryKey, CreatedAt, Base):
    """One matching decision with its structured evidence (spec §6.4)."""

    __tablename__ = "reconciliation_matches"
    __table_args__ = (
        CheckConstraint(
            "match_type IN ('one_to_one', 'one_to_many', 'many_to_one')",
            name="match_type_valid",
        ),
        CheckConstraint(
            "outcome IN ('exact_match', 'group_match', 'fee_adjusted_match', "
            "'partial_match', 'potential_match', 'mismatch')",
            name="match_outcome_valid",
        ),
        Index("ix_matches_run", "reconciliation_run_id"),
        Index("ix_matches_run_outcome", "reconciliation_run_id", "outcome"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reconciliation_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_runs.id", ondelete="CASCADE"),
        nullable=False,
    )

    match_type: Mapped[str] = mapped_column(String(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)
    matching_rule: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_version: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    items: Mapped[list["ReconciliationMatchItem"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", lazy="selectin"
    )


class ReconciliationMatchItem(Base):
    """One leg of a match — supports grouped matches without flat pairs."""

    __tablename__ = "reconciliation_match_items"
    __table_args__ = (
        CheckConstraint(
            "record_role IN ('internal', 'provider')", name="record_role_valid"
        ),
        Index(
            "uq_match_items_unique_leg",
            "reconciliation_match_id",
            "transaction_id",
            "record_role",
            unique=True,
        ),
        Index("ix_match_items_txn", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    reconciliation_match_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("reconciliation_matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transactions.id", ondelete="CASCADE"),
        nullable=False,
    )
    record_role: Mapped[str] = mapped_column(String(16), nullable=False)

    match: Mapped[ReconciliationMatch] = relationship(back_populates="items")
