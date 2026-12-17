"""Celery application configuration.

The worker is deliberately conservative: late acks + prefetch=1 mean a
worker crash redelivers the task rather than silently dropping it, and
at-least-once delivery is handled by the idempotent task design (atomic job
claiming in ``app.workers.jobs``), not by pretending delivery is exactly-once.
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "settleflow",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    task_time_limit=30 * 60,
    task_soft_time_limit=25 * 60,
    task_default_retry_delay=30,
    result_expires=60 * 60 * 24,
    broker_connection_retry_on_startup=True,
    # A dead broker must not stall the request path: bound socket I/O and skip
    # publish retries — the persisted job stays pending for the requeue sweep.
    task_publish_retry=False,
    broker_transport_options={
        "socket_connect_timeout": 5,
        "socket_timeout": 5,
    },
)
