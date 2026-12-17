"""Celery task definitions.

Each task is a thin shell: it owns a database session, delegates to the
module's processing function, and requeues itself only when the job table
says the attempt is retryable (job state — not Celery state — is the source
of truth for retries).
"""

import uuid
from typing import Any

from app.core.database import SessionLocal
from app.modules.imports.processing import process_import_job
from app.workers.celery_app import celery_app


@celery_app.task(name="settleflow.ping")
def ping() -> str:
    return "pong"


@celery_app.task(name="settleflow.imports.process", bind=True, max_retries=10)
def process_import(self: Any, job_id: str) -> str:
    with SessionLocal() as db, SessionLocal() as job_db:
        outcome = process_import_job(db, uuid.UUID(job_id), job_session=job_db)
    if outcome == "retry_later":
        raise self.retry(countdown=30)
    return outcome


@celery_app.task(
    name="settleflow.reconciliation.execute", bind=True, max_retries=5
)
def execute_reconciliation(self: Any, job_id: str) -> str:
    from app.modules.reconciliation.processing import process_run_job

    with SessionLocal() as db, SessionLocal() as job_db:
        outcome = process_run_job(db, uuid.UUID(job_id), job_session=job_db)
    if outcome == "retry_later":
        raise self.retry(countdown=30)
    return outcome
