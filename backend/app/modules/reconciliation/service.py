"""Reconciliation run lifecycle service logic."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.counters import next_reference
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.audit import service as audit
from app.modules.exceptions.models import ReconciliationException
from app.modules.imports.models import Import, ImportStatus, ImportType
from app.modules.providers.service import active_rule_version
from app.modules.reconciliation.engine import ENGINE_VERSION, NORMALIZATION_VERSION
from app.modules.reconciliation.models import (
    ReconciliationMatch,
    ReconciliationMatchItem,
    ReconciliationRun,
    RunStatus,
)
from app.modules.transactions.models import Transaction
from app.modules.users.models import User
from app.workers.models import Job

_DONE_IMPORT_STATUSES = (
    ImportStatus.COMPLETED.value,
    ImportStatus.COMPLETED_WITH_ERRORS.value,
)


def _get_import_typed(
    db: Session, organization_id: uuid.UUID, import_id: uuid.UUID, expected: str
) -> Import:
    imp = db.scalar(
        select(Import).where(
            Import.id == import_id, Import.organization_id == organization_id
        )
    )
    if imp is None:
        raise NotFoundError("Import not found")
    if imp.import_type != expected:
        raise ValidationError(
            f"Import {imp.reference} is a {imp.import_type} import; "
            f"expected {expected}",
            code="INVALID_IMPORT_TYPE",
        )
    return imp


def create_run(
    db: Session,
    user: User,
    *,
    internal_import_id: uuid.UUID,
    provider_import_id: uuid.UUID,
    idempotency_key: str | None,
) -> tuple[ReconciliationRun, bool]:
    """Create a pending run + execution job. Returns (run, deduplicated)."""
    if idempotency_key:
        existing = db.scalar(
            select(ReconciliationRun).where(
                ReconciliationRun.organization_id == user.organization_id,
                ReconciliationRun.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing, True

    internal = _get_import_typed(
        db, user.organization_id, internal_import_id, ImportType.INTERNAL.value
    )
    provider_imp = _get_import_typed(
        db, user.organization_id, provider_import_id, ImportType.PROVIDER.value
    )

    for imp in (internal, provider_imp):
        if imp.status not in _DONE_IMPORT_STATUSES:
            raise ValidationError(
                f"Import {imp.reference} is not finished processing "
                f"(status: {imp.status})",
                code="IMPORT_NOT_READY",
            )

    # Pin the provider's currently-active rule version into the snapshot —
    # the run must be reproducible even after config evolves.
    rule_version = (
        active_rule_version(db, provider_imp.provider_id)
        if provider_imp.provider_id
        else None
    )
    rule_snapshot = {
        "provider_rule_version_id": str(rule_version.id) if rule_version else None,
        "provider_rule_version": rule_version.version if rule_version else None,
        "reference_aliases": (
            (rule_version.mapping_configuration or {}).get("reference_aliases")
            or (rule_version.mapping_configuration or {}).get(
                "reference_transforms", []
            )
        )
        if rule_version
        else [],
        "fee_configuration": rule_version.fee_configuration if rule_version else None,
    }

    run = ReconciliationRun(
        organization_id=user.organization_id,
        reference=next_reference(db, user.organization_id, "reconciliation_run", "RUN"),
        internal_import_id=internal.id,
        provider_import_id=provider_imp.id,
        provider_id=provider_imp.provider_id,
        status=RunStatus.PENDING.value,
        normalization_version=NORMALIZATION_VERSION,
        matching_rules_version=(
            str(rule_version.version) if rule_version else "none"
        ),
        fee_rules_version=(
            str(rule_version.version) if rule_version else None
        ),
        engine_version=ENGINE_VERSION,
        rule_snapshot=rule_snapshot,
        idempotency_key=idempotency_key,
        created_by=user.id,
    )
    db.add(run)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ConflictError(
            "A run with this idempotency key already exists",
            code="IDEMPOTENCY_CONFLICT",
        ) from exc

    job = Job(
        organization_id=user.organization_id,
        kind="reconciliation.execute",
        payload={"run_id": str(run.id)},
        resource_type="reconciliation_run",
        resource_id=str(run.id),
    )
    db.add(job)
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="reconciliation_run.created",
        resource_type="reconciliation_run",
        resource_id=run.id,
        details={
            "reference": run.reference,
            "internal_import_id": str(internal.id),
            "provider_import_id": str(provider_imp.id),
        },
    )
    db.commit()
    return run, False


def get_run(
    db: Session, organization_id: uuid.UUID, run_id: uuid.UUID
) -> ReconciliationRun:
    run = db.scalar(
        select(ReconciliationRun).where(
            ReconciliationRun.id == run_id,
            ReconciliationRun.organization_id == organization_id,
        )
    )
    if run is None:
        raise NotFoundError("Reconciliation run not found")
    return run


def list_runs(
    db: Session,
    organization_id: uuid.UUID,
    *,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ReconciliationRun], int]:
    filters = [ReconciliationRun.organization_id == organization_id]
    if status:
        filters.append(ReconciliationRun.status == status)
    total = (
        db.scalar(
            select(func.count()).select_from(ReconciliationRun).where(*filters)
        )
        or 0
    )
    items = list(
        db.scalars(
            select(ReconciliationRun)
            .where(*filters)
            .order_by(ReconciliationRun.created_at.desc(), ReconciliationRun.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def list_matches(
    db: Session,
    organization_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    outcome: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ReconciliationMatch], int]:
    run = get_run(db, organization_id, run_id)
    filters = [ReconciliationMatch.reconciliation_run_id == run.id]
    if outcome:
        filters.append(ReconciliationMatch.outcome == outcome)
    total = (
        db.scalar(
            select(func.count()).select_from(ReconciliationMatch).where(*filters)
        )
        or 0
    )
    items = list(
        db.scalars(
            select(ReconciliationMatch)
            .options(selectinload(ReconciliationMatch.items))
            .where(*filters)
            .order_by(ReconciliationMatch.created_at, ReconciliationMatch.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def list_run_exceptions(
    db: Session,
    organization_id: uuid.UUID,
    run_id: uuid.UUID,
    *,
    exception_type: str | None = None,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
) -> tuple[list[ReconciliationException], int]:
    run = get_run(db, organization_id, run_id)
    filters = [ReconciliationException.reconciliation_run_id == run.id]
    if exception_type:
        filters.append(ReconciliationException.exception_type == exception_type)
    if status:
        filters.append(ReconciliationException.status == status)
    total = (
        db.scalar(
            select(func.count())
            .select_from(ReconciliationException)
            .where(*filters)
        )
        or 0
    )
    items = list(
        db.scalars(
            select(ReconciliationException)
            .where(*filters)
            .order_by(ReconciliationException.created_at, ReconciliationException.id)
            .offset(offset)
            .limit(limit)
        )
    )
    return items, total


def run_summary(
    db: Session, organization_id: uuid.UUID, run_id: uuid.UUID
) -> dict:
    run = get_run(db, organization_id, run_id)

    outcome_rows = db.execute(
        select(ReconciliationMatch.outcome, func.count())
        .where(ReconciliationMatch.reconciliation_run_id == run.id)
        .group_by(ReconciliationMatch.outcome)
    ).all()
    type_rows = db.execute(
        select(ReconciliationException.exception_type, func.count())
        .where(ReconciliationException.reconciliation_run_id == run.id)
        .group_by(ReconciliationException.exception_type)
    ).all()

    # Per-side consumption counts come from match items, not match rows —
    # one group match can consume many transactions on either side.
    role_counts = dict(
        db.execute(
            select(ReconciliationMatchItem.record_role, func.count())
            .join(
                ReconciliationMatch,
                ReconciliationMatchItem.reconciliation_match_id
                == ReconciliationMatch.id,
            )
            .where(ReconciliationMatch.reconciliation_run_id == run.id)
            .group_by(ReconciliationMatchItem.record_role)
        ).all()
    )
    duplicate_internal = db.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(
            Transaction.import_id == run.internal_import_id,
            Transaction.is_duplicate.is_(True),
        )
    ) or 0
    duplicate_provider = db.scalar(
        select(func.count())
        .select_from(Transaction)
        .where(
            Transaction.import_id == run.provider_import_id,
            Transaction.is_duplicate.is_(True),
        )
    ) or 0

    finished = run.status == RunStatus.COMPLETED.value
    matched_internal = role_counts.get("internal", 0)
    matched_provider = role_counts.get("provider", 0)
    return {
        "run_id": run.id,
        "status": run.status,
        "total_internal_records": run.total_internal_records,
        "total_provider_records": run.total_provider_records,
        "matched_records": run.matched_records,
        "exception_records": run.exception_records,
        "unmatched_internal": (
            run.total_internal_records - matched_internal - duplicate_internal
            if finished
            else 0
        ),
        "unmatched_provider": (
            run.total_provider_records - matched_provider - duplicate_provider
            if finished
            else 0
        ),
        "outcomes": {outcome: count for outcome, count in outcome_rows},
        "exceptions_by_type": {etype: count for etype, count in type_rows},
    }


def rerun_run(
    db: Session, user: User, run_id: uuid.UUID
) -> ReconciliationRun:
    """Re-run the same imports under the *current* rule versions.

    Produces a brand-new run with a fresh rule snapshot — the original run
    and its results stay immutable (reproducibility contract).
    """
    source = get_run(db, user.organization_id, run_id)
    run, _ = create_run(
        db,
        user,
        internal_import_id=source.internal_import_id,
        provider_import_id=source.provider_import_id,
        idempotency_key=None,
    )
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="reconciliation_run.rerun",
        resource_type="reconciliation_run",
        resource_id=run.id,
        details={
            "reference": run.reference,
            "source_run_id": str(source.id),
            "source_reference": source.reference,
        },
    )
    db.commit()
    return run


def retry_run(
    db: Session, user: User, run_id: uuid.UUID
) -> ReconciliationRun:
    """Requeue a failed run by minting a fresh execution job.

    A completed or in-flight run is never overwritten — the run's lifecycle
    is append-only per spec §5.3.
    """
    run = get_run(db, user.organization_id, run_id)
    if run.status != RunStatus.FAILED.value:
        raise ConflictError(
            f"Run {run.reference} is {run.status}; only failed runs can be retried",
            code="RUN_NOT_RETRYABLE",
        )
    job = Job(
        organization_id=user.organization_id,
        kind="reconciliation.execute",
        payload={"run_id": str(run.id)},
        resource_type="reconciliation_run",
        resource_id=str(run.id),
    )
    db.add(job)
    run.status = RunStatus.PENDING.value
    run.last_error = None
    audit.record(
        db,
        organization_id=user.organization_id,
        user_id=user.id,
        action="reconciliation_run.retried",
        resource_type="reconciliation_run",
        resource_id=run.id,
        details={"reference": run.reference},
    )
    db.commit()
    return run
