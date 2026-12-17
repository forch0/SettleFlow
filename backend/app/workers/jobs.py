"""Atomic job lifecycle helpers (implementation plan D-8).

Workers never trust message delivery. A task's first step is always
:func:`claim_job`, an atomic ``UPDATE ... WHERE status = 'pending'``. If the
claim returns nothing, some other worker owns (or finished) the job and the
task exits — duplicate deliveries become no-ops.
"""

import socket
import uuid
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.workers.models import Job, JobStatus


def worker_id() -> str:
    return f"{socket.gethostname()}"


def claim_job(db: Session, job_id: uuid.UUID, owner: str | None = None) -> Job | None:
    """Atomically claim a pending job. Returns None if already claimed/finished."""
    result = db.execute(
        update(Job)
        .where(Job.id == job_id, Job.status == JobStatus.PENDING.value)
        .values(
            status=JobStatus.RUNNING.value,
            locked_by=owner or worker_id(),
            heartbeat_at=datetime.now(UTC),
            attempts=Job.attempts + 1,
        )
        .returning(Job)
    )
    return result.scalar_one_or_none()


def heartbeat(db: Session, job_id: uuid.UUID, owner: str) -> None:
    db.execute(
        update(Job)
        .where(Job.id == job_id, Job.locked_by == owner)
        .values(heartbeat_at=datetime.now(UTC))
    )


def complete_job(db: Session, job_id: uuid.UUID, owner: str) -> None:
    db.execute(
        update(Job)
        .where(Job.id == job_id, Job.locked_by == owner)
        .values(status=JobStatus.SUCCEEDED.value, locked_by=None)
    )


def fail_job(db: Session, job_id: uuid.UUID, owner: str, error: str, *, retryable: bool) -> None:
    """Mark the job failed, or return it to pending if attempts remain.

    Retryable failures go back to ``pending`` so a requeued Celery task (or a
    manual retry) can claim them again; non-retryable or exhausted jobs stay
    ``failed`` and visible.
    """
    job = db.get(Job, job_id)
    if job is None:
        return
    next_status = (
        JobStatus.PENDING.value
        if retryable and job.attempts < job.max_attempts
        else JobStatus.FAILED.value
    )
    db.execute(
        update(Job)
        .where(Job.id == job_id, Job.locked_by == owner)
        .values(status=next_status, last_error=error[:4000], locked_by=None)
    )
