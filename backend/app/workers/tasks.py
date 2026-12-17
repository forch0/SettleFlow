"""Celery task definitions.

Real tasks (import processing, reconciliation execution, report generation)
land in Phase 2+. ``ping`` exists so the worker/broker wiring can be
smoke-tested from day one.
"""

from app.workers.celery_app import celery_app


@celery_app.task(name="settleflow.ping")
def ping() -> str:
    return "pong"
