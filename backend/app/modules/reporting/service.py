"""Aggregate reporting reads (spec §15).

All reports are org-scoped, read-only rollups — no business logic, just
grouped counts and minor-unit sums. Money is always reported per currency:
summing NGN and USD into one number would be meaningless.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.modules.exceptions.models import (
    ExceptionStatus,
    ReconciliationException,
)
from app.modules.imports.models import Import
from app.modules.periods.models import PeriodStatus, ReconciliationPeriod
from app.modules.reconciliation.models import (
    ReconciliationMatch,
    ReconciliationRun,
)
from app.modules.settlements.models import TransactionSettlement
from app.modules.transactions.models import Transaction

_OPEN_STATUSES = (
    ExceptionStatus.OPEN.value,
    ExceptionStatus.INVESTIGATING.value,
    ExceptionStatus.ESCALATED.value,
)


def _grouped_counts(
    db: Session, column: Any, *filters: ColumnElement[bool]
) -> dict[str, int]:
    rows = db.execute(
        select(column, func.count()).where(*filters).group_by(column)
    ).all()
    return {str(key): int(count) for key, count in rows}


def overview(db: Session, org_id: uuid.UUID) -> dict:
    txn_by_source = _grouped_counts(
        db, Transaction.source, Transaction.organization_id == org_id
    )
    internal_states = _grouped_counts(
        db,
        Transaction.settlement_state,
        Transaction.organization_id == org_id,
        Transaction.source == "internal",
    )
    open_exc = _grouped_counts(
        db,
        ReconciliationException.severity,
        ReconciliationException.organization_id == org_id,
        ReconciliationException.status.in_(_OPEN_STATUSES),
    )
    return {
        "transactions_by_source": txn_by_source,
        "internal_settlement_states": internal_states,
        "open_exceptions": sum(open_exc.values()),
        "open_exceptions_by_severity": open_exc,
        "runs": _grouped_counts(
            db, ReconciliationRun.status,
            ReconciliationRun.organization_id == org_id,
        ),
        "imports_total": db.scalar(
            select(func.count())
            .select_from(Import)
            .where(Import.organization_id == org_id)
        )
        or 0,
        "open_periods": db.scalar(
            select(func.count())
            .select_from(ReconciliationPeriod)
            .where(
                ReconciliationPeriod.organization_id == org_id,
                ReconciliationPeriod.status != PeriodStatus.CLOSED.value,
            )
        )
        or 0,
    }


def reconciliation_report(db: Session, org_id: uuid.UUID) -> dict:
    runs = db.scalars(
        select(ReconciliationRun).where(
            ReconciliationRun.organization_id == org_id
        )
    ).all()
    total_internal = sum(r.total_internal_records for r in runs)
    matched = sum(r.matched_records for r in runs)
    outcomes = _grouped_counts(
        db,
        ReconciliationMatch.outcome,
        ReconciliationMatch.organization_id == org_id,
    )
    by_status: dict[str, int] = {}
    for run in runs:
        by_status[run.status] = by_status.get(run.status, 0) + 1
    return {
        "runs_total": len(runs),
        "runs_by_status": by_status,
        "total_internal_records": total_internal,
        "total_provider_records": sum(
            r.total_provider_records for r in runs
        ),
        "match_decisions": matched,
        "exception_records": sum(r.exception_records for r in runs),
        "match_rate": round(matched / total_internal, 4)
        if total_internal
        else 0.0,
        "outcomes": outcomes,
    }


def exceptions_report(db: Session, org_id: uuid.UUID) -> dict:
    base = ReconciliationException.organization_id == org_id
    total = db.scalar(
        select(func.count())
        .select_from(ReconciliationException)
        .where(base)
    ) or 0
    by_status = _grouped_counts(db, ReconciliationException.status, base)
    resolved = by_status.get(ExceptionStatus.RESOLVED.value, 0) + by_status.get(
        ExceptionStatus.ACCEPTED.value, 0
    )

    # Aging buckets for outstanding work — how long has it been sitting?
    now = datetime.now(UTC)
    buckets = {"0-1d": 0, "1-3d": 0, "3-7d": 0, "7d+": 0}
    open_rows = db.scalars(
        select(ReconciliationException.created_at).where(
            base, ReconciliationException.status.in_(_OPEN_STATUSES)
        )
    ).all()
    for created in open_rows:
        age = now - created
        if age < timedelta(days=1):
            buckets["0-1d"] += 1
        elif age < timedelta(days=3):
            buckets["1-3d"] += 1
        elif age < timedelta(days=7):
            buckets["3-7d"] += 1
        else:
            buckets["7d+"] += 1

    return {
        "total": total,
        "by_status": by_status,
        "by_type": _grouped_counts(db, ReconciliationException.exception_type, base),
        "by_severity": _grouped_counts(db, ReconciliationException.severity, base),
        "resolved_total": resolved,
        "resolution_rate": round(resolved / total, 4) if total else 0.0,
        "open_aging_buckets": buckets,
    }


def settlements_report(db: Session, org_id: uuid.UUID) -> dict:
    money_rows = db.execute(
        select(
            TransactionSettlement.currency,
            func.count(),
            func.coalesce(
                func.sum(TransactionSettlement.settled_amount_minor), 0
            ),
            func.coalesce(
                func.sum(TransactionSettlement.fee_amount_minor), 0
            ),
        )
        .where(TransactionSettlement.organization_id == org_id)
        .group_by(TransactionSettlement.currency)
    ).all()
    by_currency = {
        currency: {
            "entries": int(count),
            "settled_amount_minor": int(settled),
            "fee_amount_minor": int(fees),
        }
        for currency, count, settled, fees in money_rows
    }
    return {
        "settlement_entries": sum(c["entries"] for c in by_currency.values()),
        "by_currency": by_currency,
        "internal_settlement_states": _grouped_counts(
            db,
            Transaction.settlement_state,
            Transaction.organization_id == org_id,
            Transaction.source == "internal",
        ),
    }
