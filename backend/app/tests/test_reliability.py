"""Failure matrix: job retry semantics, run failure path, metrics, reports."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.reconciliation import processing
from app.modules.reconciliation.models import ReconciliationRun
from app.modules.reconciliation.processing import process_run_job
from app.tests.helpers import (
    admin_token,
    auth_headers,
    create_run,
    execute_run,
    import_csv,
    make_provider,
)
from app.tests.test_reconciliation import INTERNAL_CSV, PROVIDER_CSV
from app.workers.models import Job, JobStatus

pytestmark = pytest.mark.integration


@pytest.fixture
def run_ready(client: TestClient, db_session: Session) -> dict:
    token = admin_token(client)
    provider_id = make_provider(client, token)
    internal = import_csv(
        client, db_session, token, INTERNAL_CSV.encode(), "internal"
    )
    provider = import_csv(
        client, db_session, token, PROVIDER_CSV.encode(), "provider", provider_id
    )
    body = create_run(client, token, internal["id"], provider["id"])
    return {"token": token, "run": body["run"]}


def _pending_job(db_session: Session, run_id: str) -> Job:
    job = db_session.scalar(
        select(Job)
        .where(
            Job.kind == "reconciliation.execute",
            Job.resource_id == run_id,
            Job.status == JobStatus.PENDING.value,
        )
        .order_by(Job.created_at)
    )
    assert job is not None
    return job


class TestFailurePath:
    def test_engine_failure_marks_run_failed_and_retryable(
        self,
        client: TestClient,
        db_session: Session,
        run_ready,
        monkeypatch: pytest.MonkeyPatch,
    ):
        run_id = run_ready["run"]["id"]
        job = _pending_job(db_session, run_id)

        def boom(*args, **kwargs) -> None:
            raise RuntimeError("simulated engine crash")

        monkeypatch.setattr(processing, "_execute_run", boom)
        outcome = process_run_job(db_session, job.id)
        assert outcome == "retry_later"

        run = db_session.get(ReconciliationRun, uuid.UUID(run_id))
        assert run is not None
        assert run.status == "failed"
        assert "simulated engine crash" in (run.last_error or "")

        # Retryable → job back to pending for the next attempt.
        db_session.expire_all()
        refetched = db_session.get(Job, job.id)
        assert refetched is not None
        assert refetched.status == JobStatus.PENDING.value
        assert refetched.attempts == 1

        # Second attempt succeeds once the fault clears.
        monkeypatch.undo()
        outcome = process_run_job(db_session, job.id)
        assert outcome == "done"
        db_session.expire_all()
        run = db_session.get(ReconciliationRun, uuid.UUID(run_id))
        assert run is not None and run.status == "completed"

    def test_missing_run_fails_job_permanently(
        self, db_session: Session, run_ready
    ):
        ghost = Job(
            kind="reconciliation.execute",
            resource_id=str(uuid.uuid4()),
            payload={},
        )
        db_session.add(ghost)
        db_session.commit()
        outcome = process_run_job(db_session, ghost.id)
        assert outcome == "failed"
        db_session.expire_all()
        job = db_session.get(Job, ghost.id)
        assert job is not None and job.status == JobStatus.FAILED.value

    def test_retry_endpoint_requeues_failed_run(
        self,
        client: TestClient,
        db_session: Session,
        run_ready,
        monkeypatch: pytest.MonkeyPatch,
    ):
        run_id = run_ready["run"]["id"]
        job = _pending_job(db_session, run_id)

        monkeypatch.setattr(
            processing,
            "_execute_run",
            lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")),
        )
        process_run_job(db_session, job.id)
        # Burn remaining attempts so the run stays failed.
        db_session.get(Job, job.id).max_attempts = 1  # type: ignore[union-attr]
        process_run_job(db_session, job.id)
        db_session.expire_all()
        run = db_session.get(ReconciliationRun, uuid.UUID(run_id))
        assert run is not None and run.status == "failed"

        monkeypatch.undo()
        resp = client.post(
            f"/api/v1/reconciliation-runs/{run_id}/retry",
            headers=auth_headers(run_ready["token"]),
        )
        assert resp.status_code == 202, resp.text

        new_job = _pending_job(db_session, run_id)
        assert new_job.id != job.id
        assert process_run_job(db_session, new_job.id) == "done"


class TestClaimRace:
    def test_double_claim_is_noop(self, db_session: Session, run_ready):
        run_id = run_ready["run"]["id"]
        job = _pending_job(db_session, run_id)
        assert process_run_job(db_session, job.id) == "done"
        # A duplicate delivery on a finished job is a no-op.
        assert process_run_job(db_session, job.id) == "already_claimed"


class TestObservability:
    def test_metrics_endpoint_exposes_prometheus(
        self, client: TestClient, run_ready
    ):
        # Generate some traffic first.
        client.get("/api/v1/periods", headers=auth_headers(run_ready["token"]))
        resp = client.get("/metrics")
        assert resp.status_code == 200
        body = resp.text
        assert "settleflow_http_requests_total" in body
        assert "settleflow_http_request_duration_seconds" in body
        # Route templates, not raw UUID paths (labels are router-relative).
        assert 'route="/periods"' in body

    def test_reports_endpoints(self, client: TestClient, db_session, run_ready):
        execute_run(db_session, run_ready["run"]["id"])
        headers = auth_headers(run_ready["token"])
        for name in ("overview", "reconciliation", "exceptions", "settlements"):
            resp = client.get(f"/api/v1/reports/{name}", headers=headers)
            assert resp.status_code == 200, f"{name}: {resp.text}"
        recon = client.get("/api/v1/reports/reconciliation", headers=headers)
        assert recon.json()["runs_total"] == 1
        exc = client.get("/api/v1/reports/exceptions", headers=headers)
        assert exc.json()["total"] == 3
