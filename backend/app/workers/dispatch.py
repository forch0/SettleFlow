"""Job dispatch: route a persisted job to a worker.

``SETTLEFLOW_DISPATCH_MODE`` selects the transport: ``celery`` publishes to
the broker; ``inline`` runs the job synchronously on a fresh session (local
demos without Redis); ``disabled`` leaves it pending for explicit processing
(tests, replay tooling).
"""

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.workers.celery_app import celery_app
from app.workers.models import Job

logger = logging.getLogger("settleflow.dispatch")

_TASK_NAMES = {
    "import.process": "settleflow.imports.process",
    "reconciliation.execute": "settleflow.reconciliation.execute",
}

_HANDLERS = {
    "import.process": "app.modules.imports.processing:process_import_job",
    "reconciliation.execute": (
        "app.modules.reconciliation.processing:process_run_job"
    ),
}


def _run_inline(job: Job) -> None:
    import importlib

    module_path, func_name = _HANDLERS[job.kind].split(":")
    handler = getattr(importlib.import_module(module_path), func_name)
    with SessionLocal() as db:
        handler(db, job.id, job_session=None)


def dispatch_job(db: Session, kind: str, resource_id: str) -> None:
    """Route the job for the given resource to a worker (or run inline).

    Broker failures never fail the request: the job row is already committed
    and stays ``pending`` — a stale-job requeue picks it up later.
    """
    job = db.scalar(
        select(Job).where(Job.kind == kind, Job.resource_id == resource_id)
    )
    if job is None:
        return
    mode = get_settings().dispatch_mode
    if mode == "disabled":
        return
    if mode == "inline":
        _run_inline(job)
        return
    try:
        celery_app.send_task(_TASK_NAMES[kind], args=[str(job.id)])
    except Exception:
        logger.warning("broker unreachable; job %s (%s) left pending", job.id, kind)
