"""Integration tests: run creation, execution, results, lifecycle."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.exceptions.models import ReconciliationException
from app.modules.reconciliation.models import ReconciliationMatch, ReconciliationRun
from app.modules.reconciliation.processing import process_run_job
from app.tests.helpers import auth_headers, login, provision_org
from app.workers.models import Job

pytestmark = pytest.mark.integration

PASSWORD = "s3cure-passphrase"

INTERNAL_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-001,25000.00,NGN,2026-12-10T10:30:00Z,successful\n"
    "TXN-002,1500.50,USD,2026-12-10T11:00:00Z,successful\n"
    "TXN-003,45000,NGN,2026-12-11T09:15:00Z,successful\n"
    "TXN-004,100,NGN,2026-12-11T10:00:00Z,failed\n"
)

PROVIDER_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-001,25000.00,NGN,2026-12-10T10:30:00Z,successful\n"
    "TXN-002,1600.00,USD,2026-12-10T11:00:00Z,successful\n"
    "PRV-ORPHAN,777.00,NGN,2026-12-12T08:00:00Z,successful\n"
)


def _token(client: TestClient) -> str:
    provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
    return login(client, "admin@acme.dev", PASSWORD)


def _make_provider(client: TestClient, token: str) -> str:
    resp = client.post(
        "/api/v1/providers",
        headers=auth_headers(token),
        json={"name": "PayLocal", "provider_code": "paylocal"},
    )
    provider_id = resp.json()["id"]
    resp = client.post(
        f"/api/v1/providers/{provider_id}/versions",
        headers=auth_headers(token),
        json={
            "mapping_configuration": {
                "columns": {
                    "reference": "reference",
                    "amount": "amount",
                    "currency": "currency",
                    "transaction_date": "transaction_date",
                    "status": "status",
                }
            },
            "effective_from": "2026-01-01T00:00:00Z",
        },
    )
    assert resp.status_code == 201, resp.text
    return provider_id


def _import_file(
    client: TestClient,
    db_session: Session,
    token: str,
    content: bytes,
    import_type: str,
    provider_id: str | None = None,
) -> dict:
    data = {"provider_id": provider_id} if provider_id else {}
    resp = client.post(
        f"/api/v1/imports/{import_type}",
        headers=auth_headers(token),
        files={"file": ("data.csv", content, "text/csv")},
        data=data,
    )
    assert resp.status_code == 202, resp.text
    imp = resp.json()["import"]
    job = db_session.scalar(
        select(Job).where(Job.kind == "import.process", Job.resource_id == imp["id"])
    )
    assert job is not None
    from app.modules.imports.processing import process_import_job

    process_import_job(db_session, job.id)
    return imp


def _create_run(
    client: TestClient, token: str, internal_id: str, provider_id: str,
    idem_key: str | None = None,
) -> dict:
    headers = auth_headers(token)
    if idem_key:
        headers["Idempotency-Key"] = idem_key
    resp = client.post(
        "/api/v1/reconciliation-runs",
        headers=headers,
        json={
            "internal_import_id": internal_id,
            "provider_import_id": provider_id,
        },
    )
    assert resp.status_code == 202, resp.text
    return resp.json()


def _execute(db_session: Session, run_id: str) -> str:
    job = db_session.scalar(
        select(Job).where(
            Job.kind == "reconciliation.execute", Job.resource_id == run_id
        )
    )
    assert job is not None
    return process_run_job(db_session, job.id)


@pytest.fixture
def prepared(client: TestClient, db_session: Session) -> dict:
    """A processed internal import + provider import ready to reconcile."""
    token = _token(client)
    provider_id = _make_provider(client, token)
    internal = _import_file(
        client, db_session, token, INTERNAL_CSV.encode(), "internal"
    )
    provider = _import_file(
        client, db_session, token, PROVIDER_CSV.encode(), "provider", provider_id
    )
    return {"token": token, "internal": internal, "provider": provider}


class TestRunLifecycle:
    def test_run_executes_and_produces_evidence(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        assert body["run"]["reference"].startswith("RUN-")

        outcome = _execute(db_session, run_id)
        assert outcome == "done"

        run = db_session.get(ReconciliationRun, uuid.UUID(run_id))
        assert run is not None
        assert run.status == "completed"
        assert run.total_internal_records == 4
        assert run.total_provider_records == 3

        matches = db_session.scalars(
            select(ReconciliationMatch).where(
                ReconciliationMatch.reconciliation_run_id == run.id
            )
        ).all()
        outcomes = sorted(m.outcome for m in matches)
        # TXN-001 exact, TXN-002 amount mismatch
        assert outcomes == ["exact_match", "mismatch"]

        exceptions = db_session.scalars(
            select(ReconciliationException).where(
                ReconciliationException.reconciliation_run_id == run.id
            )
        ).all()
        types = sorted(e.exception_type for e in exceptions)
        # amount mismatch pair, missing TXN-003, orphan provider record.
        # TXN-004 is failed — no settlement expected, no exception.
        assert types == [
            "amount_mismatch",
            "missing_settlement",
            "unknown_provider_transaction",
        ]
        # Exception refs are sequential per org.
        refs = [e.reference for e in exceptions]
        assert all(r.startswith("EXC-") for r in refs)

        # Evidence explains the mismatch without source-code reading.
        mismatch = next(m for m in matches if m.outcome == "mismatch")
        checks = {c["field"]: c for c in mismatch.evidence["checks"]}
        assert checks["amount_minor"]["expected"] == 150_050
        assert checks["amount_minor"]["observed"] == 160_000
        assert checks["currency"]["passed"] is True
        assert mismatch.items
        roles = {i.record_role for i in mismatch.items}
        assert roles == {"internal", "provider"}

    def test_summary_numbers(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        _execute(db_session, run_id)

        resp = client.get(
            f"/api/v1/reconciliation-runs/{run_id}/summary",
            headers=auth_headers(prepared["token"]),
        )
        assert resp.status_code == 200
        summary = resp.json()
        assert summary["total_internal_records"] == 4
        assert summary["total_provider_records"] == 3
        assert summary["matched_records"] == 2
        assert summary["unmatched_internal"] == 2  # TXN-003 + failed TXN-004
        assert summary["unmatched_provider"] == 1  # PRV-ORPHAN
        assert summary["outcomes"] == {"exact_match": 1, "mismatch": 1}

    def test_idempotency_key_replays_run(
        self, client: TestClient, db_session: Session, prepared
    ):
        first = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
            idem_key="run-key-1",
        )
        second = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
            idem_key="run-key-1",
        )
        assert second["deduplicated"] is True
        assert second["run"]["id"] == first["run"]["id"]

        count = db_session.scalar(
            select(func.count()).select_from(ReconciliationRun)
        )
        assert count == 1

    def test_retry_rejects_non_failed_run(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        _execute(db_session, body["run"]["id"])
        resp = client.post(
            f"/api/v1/reconciliation-runs/{body['run']['id']}/retry",
            headers=auth_headers(prepared["token"]),
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "RUN_NOT_RETRYABLE"

    def test_run_on_unfinished_import_rejected(
        self, client: TestClient, db_session: Session, prepared
    ):
        # Upload a new internal file but never process it (content differs so
        # it doesn't dedupe onto the already-completed import).
        other_csv = INTERNAL_CSV.replace("TXN-001", "TXN-777")
        resp = client.post(
            "/api/v1/imports/internal",
            headers=auth_headers(prepared["token"]),
            files={"file": ("pending.csv", other_csv.encode(), "text/csv")},
        )
        pending_import = resp.json()["import"]
        resp = client.post(
            "/api/v1/reconciliation-runs",
            headers=auth_headers(prepared["token"]),
            json={
                "internal_import_id": pending_import["id"],
                "provider_import_id": prepared["provider"]["id"],
            },
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "IMPORT_NOT_READY"

    def test_wrong_import_type_rejected(
        self, client: TestClient, db_session: Session, prepared
    ):
        resp = client.post(
            "/api/v1/reconciliation-runs",
            headers=auth_headers(prepared["token"]),
            json={
                "internal_import_id": prepared["provider"]["id"],
                "provider_import_id": prepared["internal"]["id"],
            },
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "INVALID_IMPORT_TYPE"

    def test_cross_org_run_invisible(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        provision_org(client, "Org B", "admin@b.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        resp = client.get(
            f"/api/v1/reconciliation-runs/{body['run']['id']}",
            headers=auth_headers(token_b),
        )
        assert resp.status_code == 404

    def test_reprocessing_finished_job_is_noop(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = _create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        _execute(db_session, run_id)
        outcome = _execute(db_session, run_id)  # second claim on finished job
        assert outcome == "already_claimed"

        matches = db_session.scalar(
            select(func.count())
            .select_from(ReconciliationMatch)
            .where(ReconciliationMatch.reconciliation_run_id == uuid.UUID(run_id))
        )
        assert matches == 2
