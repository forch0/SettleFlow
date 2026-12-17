"""Worker-side import processing.

Transaction discipline: the file is parsed and persisted inside **one**
transaction — a crash rolls everything back and a retry starts clean, so
import counters can never drift from persisted rows. Job bookkeeping
(claim/heartbeat/failure marks) uses a separate session so it stays visible
while the file transaction is open.
"""

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.imports.models import Import, ImportRowError, ImportStatus
from app.modules.imports.parsing import (
    MAX_STORED_ROW_ERRORS,
    ParsedRow,
    apply_column_mapping,
    iter_csv_rows,
    iter_xlsx_rows,
    missing_canonical_fields,
    validate_row,
)
from app.modules.imports.storage import FileStore
from app.modules.providers.models import ProviderRuleVersion
from app.modules.transactions.models import Transaction, TransactionSource
from app.workers.jobs import claim_job, complete_job, fail_job, worker_id
from app.workers.models import Job

logger = logging.getLogger("settleflow.imports")

INSERT_BATCH_SIZE = 500
PROGRESS_EVERY_ROWS = 2_000


def _load_mapping(db: Session, imp: Import) -> dict[str, str] | None:
    """Provider column mapping pinned at upload time, if this is a provider import."""
    if imp.provider_rule_version_id is None:
        return None
    version = db.get(ProviderRuleVersion, imp.provider_rule_version_id)
    if version is None:
        return None
    columns = (version.mapping_configuration or {}).get("columns") or {}
    return {field: col for field, col in columns.items() if col}


def _load_status_map(db: Session, imp: Import) -> dict[str, str]:
    if imp.provider_rule_version_id is None:
        return {}
    version = db.get(ProviderRuleVersion, imp.provider_rule_version_id)
    if version is None:
        return {}
    raw = (version.mapping_configuration or {}).get("status_map") or {}
    return {str(k).lower(): str(v).lower() for k, v in raw.items()}


def _existing_references(
    db: Session,
    organization_id: uuid.UUID,
    source: str,
    provider_id: uuid.UUID | None,
    references: list[str],
) -> dict[str, uuid.UUID]:
    """External refs already persisted → owning transaction id."""
    if not references:
        return {}
    conditions = [
        Transaction.organization_id == organization_id,
        Transaction.source == source,
        Transaction.normalized_reference.in_(references),
        Transaction.is_duplicate.is_(False),
    ]
    if provider_id is None:
        conditions.append(Transaction.provider_id.is_(None))
    else:
        conditions.append(Transaction.provider_id == provider_id)
    rows = db.execute(
        select(Transaction.normalized_reference, Transaction.id).where(*conditions)
    ).all()
    return {ref: tx_id for ref, tx_id in rows}


def _report_progress(hb_db: Session | None, job_id: uuid.UUID, processed: int) -> None:
    if hb_db is None:
        return
    hb_db.execute(
        update(Job)
        .where(Job.id == job_id)
        .values(
            heartbeat_at=datetime.now(UTC),
            payload=Job.payload.concat({"processed": processed}),
        )
    )
    hb_db.commit()


def process_import_job(
    db: Session, job_id: uuid.UUID, *, job_session: Session | None = None
) -> str:
    """Claim and run an ``import.process`` job. Returns an outcome string.

    ``db`` carries the file transaction; ``job_session`` (optional, used by
    real workers) reports heartbeats/progress outside that transaction.

    Outcomes: ``"done"``, ``"already_claimed"``, ``"retry_later"``, ``"failed"``.
    """
    owner = worker_id()
    job = claim_job(db, job_id, owner)
    if job is None:
        return "already_claimed"
    db.commit()

    imp = db.get(Import, uuid.UUID(str(job.resource_id)))
    if imp is None:
        fail_job(db, job_id, owner, "import record missing", retryable=False)
        db.commit()
        return "failed"

    try:
        _run_import(db, job, imp, job_session)
        complete_job(db, job_id, owner)
        db.commit()
        return "done"
    except Exception as exc:
        db.rollback()
        logger.exception("import %s processing failed", imp.id)
        imp = db.get(Import, imp.id)
        if imp is not None:
            imp.status = ImportStatus.FAILED.value
            imp.last_error = str(exc)[:4000]
            db.commit()
        fail_job(db, job_id, owner, str(exc), retryable=True)
        db.commit()
        return "retry_later"


class _RowSink:
    """Batches validated rows, flags duplicate identities, collects row errors.

    Duplicates are detected on the *normalized* reference — the identity the
    matching engine keys on — both within the file and against rows already
    persisted for the same source/provider scope.
    """

    def __init__(self, db: Session, imp: Import) -> None:
        self._db = db
        self._imp = imp
        self.counters = {"total": 0, "accepted": 0, "rejected": 0, "duplicate": 0}
        self.pending_errors: list[ImportRowError] = []
        self._seen_in_file: dict[str, uuid.UUID] = {}
        self._batch: list[dict[str, Any]] = []

    def reject(
        self, row_number: int, code: str, message: str, raw: dict[str, Any]
    ) -> None:
        self.counters["rejected"] += 1
        if len(self.pending_errors) < MAX_STORED_ROW_ERRORS:
            self.pending_errors.append(
                ImportRowError(
                    import_id=self._imp.id,
                    row_number=row_number,
                    error_code=code,
                    error_message=message[:2000],
                    original_data=raw,
                )
            )

    def add_parsed(self, p: ParsedRow) -> None:
        imp = self._imp
        self._batch.append(
            {
                # Client-side id so in-file duplicates can point at the
                # original before flush assigns one.
                "id": uuid.uuid4(),
                "organization_id": imp.organization_id,
                "import_id": imp.id,
                "provider_id": imp.provider_id,
                "source": (
                    TransactionSource.PROVIDER.value
                    if imp.import_type == "provider"
                    else TransactionSource.INTERNAL.value
                ),
                "row_number": p.row_number,
                "external_reference": p.external_reference,
                "normalized_reference": p.normalized_reference,
                "amount_minor": p.amount_minor,
                "currency": p.currency,
                "gross_amount_minor": p.gross_amount_minor,
                "fee_amount_minor": p.fee_amount_minor,
                "net_amount_minor": p.net_amount_minor,
                "transaction_status": p.transaction_status,
                "transaction_date": p.transaction_date,
                "settlement_date": p.settlement_date,
                "provider_reference": p.provider_reference,
                "settlement_batch_reference": p.settlement_batch_reference,
                "original_data": p.original_data,
            }
        )
        if len(self._batch) >= INSERT_BATCH_SIZE:
            self.flush()

    def flush(self) -> None:
        if not self._batch:
            return
        imp = self._imp
        refs = [r["normalized_reference"] for r in self._batch]
        existing = _existing_references(
            self._db, imp.organization_id, imp.import_type, imp.provider_id, refs
        )
        for record in self._batch:
            ref = record["normalized_reference"]
            if ref in self._seen_in_file or ref in existing:
                self.counters["duplicate"] += 1
                record["is_duplicate"] = True
                record["duplicate_of_id"] = existing.get(ref) or self._seen_in_file.get(
                    ref
                )
            else:
                self.counters["accepted"] += 1
                self._seen_in_file[ref] = record["id"]
            self._db.add(Transaction(**record))
        self._db.flush()
        self._batch.clear()


def _resolve_mapping(
    headers: set[str], mapping: dict[str, str] | None, sink: _RowSink
) -> dict[str, str] | None:
    """Column→field map for the file, or ``None`` if required columns are absent."""
    canonical_map = mapping or {field: field for field in headers}
    missing = missing_canonical_fields(headers, canonical_map)
    if missing:
        sink.reject(
            0,
            "INVALID_HEADERS",
            f"Required columns not found: {', '.join(missing)}",
            {"headers": sorted(headers)},
        )
        return None
    return canonical_map


def _map_status(
    mapped: dict[str, Any], status_map: dict[str, str]
) -> dict[str, Any]:
    raw_status = mapped.get("status")
    if status_map and raw_status is not None:
        key = str(raw_status).strip().lower()
        mapped["status"] = status_map.get(key, raw_status)
    return mapped


def _consume_rows(
    row_iter: Iterator[tuple[int, dict[str, Any]]],
    *,
    sink: _RowSink,
    imp: Import,
    job: Job,
    job_session: Session | None,
    mapping: dict[str, str] | None,
    status_map: dict[str, str],
) -> None:
    settings = get_settings()
    canonical_map: dict[str, str] | None = None
    for row_number, raw_row in row_iter:
        if canonical_map is None:
            canonical_map = _resolve_mapping(set(raw_row.keys()), mapping, sink)
            if canonical_map is None:
                return

        if sink.counters["total"] >= settings.max_import_rows:
            imp.row_limit_hit = True
            return
        sink.counters["total"] += 1

        mapped = _map_status(
            apply_column_mapping(raw_row, canonical_map), status_map
        )
        result = validate_row(row_number, mapped)
        if result.error is not None:
            error = result.error
            sink.reject(
                error.row_number, error.error_code, error.error_message,
                error.original_data,
            )
            continue
        assert result.parsed is not None
        sink.add_parsed(result.parsed)

        if sink.counters["total"] % PROGRESS_EVERY_ROWS == 0:
            sink.flush()
            _report_progress(job_session, job.id, sink.counters["total"])

    sink.flush()


def _run_import(
    db: Session, job: Job, imp: Import, job_session: Session | None
) -> None:
    imp.status = ImportStatus.PROCESSING.value
    db.flush()

    store = FileStore()
    suffix = (job.payload or {}).get("file_extension", ".csv")
    sink = _RowSink(db, imp)

    stream = store.open(imp.storage_path)
    try:
        row_iter: Iterator[tuple[int, dict[str, Any]]] = (
            iter_xlsx_rows(stream)
            if suffix == ".xlsx"
            else iter_csv_rows(stream)
        )
        _consume_rows(
            row_iter,
            sink=sink,
            imp=imp,
            job=job,
            job_session=job_session,
            mapping=_load_mapping(db, imp),
            status_map=_load_status_map(db, imp),
        )
        sink.flush()
        db.add_all(sink.pending_errors)
    finally:
        stream.close()

    counters = sink.counters
    imp.total_records = counters["total"]
    imp.accepted_records = counters["accepted"]
    imp.rejected_records = counters["rejected"]
    imp.duplicate_records = counters["duplicate"]
    imp.completed_at = datetime.now(UTC)
    imp.status = (
        ImportStatus.COMPLETED.value
        if counters["rejected"] == 0
        else ImportStatus.COMPLETED_WITH_ERRORS.value
    )
    # No commit here — the caller commits the import's final state and the
    # job completion in ONE transaction, so they can never diverge.
