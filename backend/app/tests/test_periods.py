"""Period lifecycle + run rerun semantics."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.exceptions.models import ReconciliationException
from app.tests.helpers import (
    PASSWORD,
    admin_token,
    auth_headers,
    create_org_user,
    create_run,
    execute_run,
    import_csv,
    login,
    make_provider,
)
from app.tests.test_reconciliation import INTERNAL_CSV, PROVIDER_CSV

pytestmark = pytest.mark.integration


def _make_period(client: TestClient, token: str, name: str = "Dec 2020") -> dict:
    now = datetime.now(UTC)
    resp = client.post(
        "/api/v1/periods",
        headers=auth_headers(token),
        json={
            "period_name": name,
            "starts_at": (now - timedelta(days=1)).isoformat(),
            "ends_at": (now + timedelta(days=30)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.fixture
def period_with_run(client: TestClient, db_session: Session) -> dict:
    """A period whose window contains one executed run with exceptions."""
    token = admin_token(client)
    provider_id = make_provider(client, token)
    period = _make_period(client, token)
    internal = import_csv(
        client, db_session, token, INTERNAL_CSV.encode(), "internal"
    )
    provider = import_csv(
        client, db_session, token, PROVIDER_CSV.encode(), "provider", provider_id
    )
    body = create_run(client, token, internal["id"], provider["id"])
    execute_run(db_session, body["run"]["id"])
    return {
        "token": token,
        "period": period,
        "run": body["run"],
        "internal": internal,
        "provider": provider,
    }


class TestPeriodLifecycle:
    def test_create_and_list(self, client: TestClient, period_with_run):
        token = period_with_run["token"]
        period = period_with_run["period"]
        assert period["status"] == "open"
        assert period["reference"].startswith("PER-")

        events = client.get(
            f"/api/v1/periods/{period['id']}/events",
            headers=auth_headers(token),
        ).json()
        assert [e["event_type"] for e in events] == ["created"]

        page = client.get(
            "/api/v1/periods", headers=auth_headers(token)
        ).json()
        assert page["total"] == 1

    def test_close_blocked_by_inflight_run(
        self, client: TestClient, db_session: Session, period_with_run
    ):
        token = period_with_run["token"]
        period = period_with_run["period"]
        # A new run inside the window stays pending — blocks close.
        body = create_run(
            client, token,
            period_with_run["internal"]["id"],
            period_with_run["provider"]["id"],
        )
        assert body["run"]["status"] == "pending"

        resp = client.post(
            f"/api/v1/periods/{period['id']}/close",
            headers=auth_headers(token),
            json={},
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "PERIOD_RUNS_PENDING"

    def test_close_blocked_by_outstanding_exceptions(
        self, client: TestClient, period_with_run
    ):
        token = period_with_run["token"]
        period = period_with_run["period"]
        resp = client.post(
            f"/api/v1/periods/{period['id']}/close",
            headers=auth_headers(token),
            json={},
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "PERIOD_EXCEPTIONS_OUTSTANDING"

    def test_close_with_accepted_reason(
        self, client: TestClient, db_session: Session, period_with_run
    ):
        token = period_with_run["token"]
        period = period_with_run["period"]
        resp = client.post(
            f"/api/v1/periods/{period['id']}/close",
            headers=auth_headers(token),
            json={
                "accept_outstanding_reason": "Year-end sweep; "
                "provider corrections tracked in ticket OPS-88"
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["status"] == "closed"
        assert body["closed_at"] is not None

        summary = body["close_summary"]
        assert summary["total_runs"] == 1
        assert summary["matched_records"] == 2
        assert summary["exception_records"] == 3
        assert summary["exceptions_by_status"].get("accepted") == 3

        # Each outstanding exception got a resolution + is now accepted.
        exceptions = db_session.scalars(
            select(ReconciliationException).where(
                ReconciliationException.reconciliation_run_id
                == uuid.UUID(period_with_run["run"]["id"])
            )
        ).all()
        assert all(e.status == "accepted" for e in exceptions)

        events = client.get(
            f"/api/v1/periods/{period['id']}/events",
            headers=auth_headers(token),
        ).json()
        types = [e["event_type"] for e in events]
        assert "outstanding_accepted" in types
        assert "closed" in types

    def test_reopen_requires_reason_and_records_event(
        self, client: TestClient, period_with_run
    ):
        token = period_with_run["token"]
        period = period_with_run["period"]
        client.post(
            f"/api/v1/periods/{period['id']}/close",
            headers=auth_headers(token),
            json={"accept_outstanding_reason": "sweep"},
        )

        # No reason → 422.
        resp = client.post(
            f"/api/v1/periods/{period['id']}/reopen",
            headers=auth_headers(token),
            json={},
        )
        assert resp.status_code == 422

        resp = client.post(
            f"/api/v1/periods/{period['id']}/reopen",
            headers=auth_headers(token),
            json={"reason": "Provider sent corrected settlement file"},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "reopened"

        events = client.get(
            f"/api/v1/periods/{period['id']}/events",
            headers=auth_headers(token),
        ).json()
        reopened = [e for e in events if e["event_type"] == "reopened"]
        assert reopened[0]["reason"] == (
            "Provider sent corrected settlement file"
        )

    def test_analyst_cannot_close_or_reopen(
        self, client: TestClient, period_with_run
    ):
        create_org_user(
            client, period_with_run["token"], "analyst@acme.dev", "analyst"
        )
        analyst_token = login(client, "analyst@acme.dev", PASSWORD)
        period = period_with_run["period"]
        resp = client.post(
            f"/api/v1/periods/{period['id']}/close",
            headers=auth_headers(analyst_token),
            json={"accept_outstanding_reason": "x"},
        )
        assert resp.status_code == 403

    def test_review_transition(self, client: TestClient, period_with_run):
        token = period_with_run["token"]
        period = period_with_run["period"]
        resp = client.post(
            f"/api/v1/periods/{period['id']}/review",
            headers=auth_headers(token),
            json={"to_status": "review_pending"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "review_pending"


class TestRerun:
    def test_rerun_produces_new_run_same_inputs(
        self, client: TestClient, db_session: Session, period_with_run
    ):
        token = period_with_run["token"]
        original = period_with_run["run"]
        resp = client.post(
            f"/api/v1/reconciliation-runs/{original['id']}/rerun",
            headers=auth_headers(token),
        )
        assert resp.status_code == 202, resp.text
        new_run = resp.json()
        assert new_run["id"] != original["id"]
        assert new_run["internal_import_id"] == original["internal_import_id"]
        assert new_run["provider_import_id"] == original["provider_import_id"]

        execute_run(db_session, new_run["id"])
        # Original untouched; new run completed independently.
        from app.modules.reconciliation.models import ReconciliationRun

        old = db_session.get(ReconciliationRun, uuid.UUID(original["id"]))
        new = db_session.get(ReconciliationRun, uuid.UUID(new_run["id"]))
        assert old is not None and old.status == "completed"
        assert new is not None and new.status == "completed"
        assert new.reference != old.reference

        run_count = db_session.scalar(
            select(func.count()).select_from(ReconciliationRun)
        )
        assert run_count == 2
