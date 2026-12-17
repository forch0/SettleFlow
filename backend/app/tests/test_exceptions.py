"""Exception lifecycle: state machine, notes, assignment, resolutions."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.exceptions.models import ReconciliationException
from app.modules.users.models import User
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
    provision_org,
)
from app.tests.test_reconciliation import INTERNAL_CSV, PROVIDER_CSV

pytestmark = pytest.mark.integration


@pytest.fixture
def triaged(client: TestClient, db_session: Session) -> dict:
    """An executed run with exceptions to triage."""
    token = admin_token(client)
    provider_id = make_provider(client, token)
    internal = import_csv(
        client, db_session, token, INTERNAL_CSV.encode(), "internal"
    )
    provider = import_csv(
        client, db_session, token, PROVIDER_CSV.encode(), "provider", provider_id
    )
    body = create_run(client, token, internal["id"], provider["id"])
    execute_run(db_session, body["run"]["id"])
    exc = db_session.scalar(
        select(ReconciliationException).where(
            ReconciliationException.reconciliation_run_id
            == uuid.UUID(body["run"]["id"]),
            ReconciliationException.exception_type == "amount_mismatch",
        )
    )
    assert exc is not None
    return {"token": token, "run": body["run"], "exception_id": str(exc.id)}


def _transition(client: TestClient, token: str, exc_id: str, to: str):
    return client.post(
        f"/api/v1/exceptions/{exc_id}/transition",
        headers=auth_headers(token),
        json={"to_status": to, "reason": "checking"},
    )


class TestStateMachine:
    def test_open_to_investigating(self, client: TestClient, triaged):
        resp = _transition(
            client, triaged["token"], triaged["exception_id"], "investigating"
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "investigating"

        events = client.get(
            f"/api/v1/exceptions/{triaged['exception_id']}/events",
            headers=auth_headers(triaged["token"]),
        ).json()
        assert len(events) == 1
        assert events[0]["event_type"] == "status_change"
        assert events[0]["from_status"] == "open"
        assert events[0]["to_status"] == "investigating"

    def test_open_cannot_jump_to_escalated(self, client: TestClient, triaged):
        resp = _transition(
            client, triaged["token"], triaged["exception_id"], "escalated"
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "INVALID_TRANSITION"

    def test_terminal_status_needs_resolution_record(
        self, client: TestClient, triaged
    ):
        _transition(
            client, triaged["token"], triaged["exception_id"], "investigating"
        )
        resp = _transition(
            client, triaged["token"], triaged["exception_id"], "resolved"
        )
        # Schema rejects non-investigating/escalated targets outright.
        assert resp.status_code == 422

    def test_escalated_returns_to_investigating(
        self, client: TestClient, triaged
    ):
        exc_id = triaged["exception_id"]
        _transition(client, triaged["token"], exc_id, "investigating")
        resp = _transition(client, triaged["token"], exc_id, "escalated")
        assert resp.status_code == 200
        resp = _transition(client, triaged["token"], exc_id, "investigating")
        assert resp.status_code == 200

    def test_resolved_is_terminal(
        self, client: TestClient, db_session: Session, triaged
    ):
        exc_id = triaged["exception_id"]
        _transition(client, triaged["token"], exc_id, "investigating")
        resp = client.post(
            f"/api/v1/exceptions/{exc_id}/resolve",
            headers=auth_headers(triaged["token"]),
            json={
                "outcome": "resolved",
                "category": "provider_settlement_delay",
                "explanation": "Provider confirmed late settlement file.",
            },
        )
        assert resp.status_code == 201, resp.text
        resolution = resp.json()
        assert resolution["outcome"] == "resolved"
        assert resolution["resolved_by"] is not None

        # Detail endpoint embeds the resolution.
        detail = client.get(
            f"/api/v1/exceptions/{exc_id}",
            headers=auth_headers(triaged["token"]),
        ).json()
        assert detail["status"] == "resolved"
        assert detail["resolution"]["category"] == "provider_settlement_delay"

        # Terminal: every further transition fails.
        for target in ("investigating", "escalated"):
            resp = _transition(client, triaged["token"], exc_id, target)
            assert resp.status_code == 409

        # And double-resolution is rejected.
        resp = client.post(
            f"/api/v1/exceptions/{exc_id}/resolve",
            headers=auth_headers(triaged["token"]),
            json={
                "outcome": "accepted",
                "category": "other",
                "explanation": "second attempt",
            },
        )
        assert resp.status_code == 409


class TestNotesAndAssignment:
    def test_notes_are_append_only(self, client: TestClient, triaged):
        exc_id = triaged["exception_id"]
        for text in ("first look", "confirmed with provider"):
            resp = client.post(
                f"/api/v1/exceptions/{exc_id}/notes",
                headers=auth_headers(triaged["token"]),
                json={"body": text},
            )
            assert resp.status_code == 201, resp.text
        notes = client.get(
            f"/api/v1/exceptions/{exc_id}/notes",
            headers=auth_headers(triaged["token"]),
        ).json()
        assert [n["body"] for n in notes] == [
            "first look",
            "confirmed with provider",
        ]
        assert all(n["author_user_id"] for n in notes)

    def test_assignment_records_event(self, client: TestClient, triaged):
        analyst = create_org_user(
            client, triaged["token"], "analyst@acme.dev", "analyst"
        )
        resp = client.post(
            f"/api/v1/exceptions/{triaged['exception_id']}/assign",
            headers=auth_headers(triaged["token"]),
            json={"user_id": analyst["id"]},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["assigned_to"] == analyst["id"]

        events = client.get(
            f"/api/v1/exceptions/{triaged['exception_id']}/events",
            headers=auth_headers(triaged["token"]),
        ).json()
        assert any(e["event_type"] == "assignment" for e in events)

    def test_assign_rejects_foreign_user(
        self, client: TestClient, db_session: Session, triaged
    ):
        provision_org(client, "Org B", "admin@b.dev", PASSWORD)
        other_admin_id = db_session.scalar(
            select(User.id).where(User.email == "admin@b.dev")
        )
        assert other_admin_id is not None
        resp = client.post(
            f"/api/v1/exceptions/{triaged['exception_id']}/assign",
            headers=auth_headers(triaged["token"]),
            json={"user_id": str(other_admin_id)},
        )
        assert resp.status_code == 404


class TestAccess:
    def test_org_wide_list_and_filters(self, client: TestClient, triaged):
        resp = client.get(
            "/api/v1/exceptions?status=open",
            headers=auth_headers(triaged["token"]),
        )
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

        resp = client.get(
            "/api/v1/exceptions?exception_type=amount_mismatch",
            headers=auth_headers(triaged["token"]),
        )
        assert resp.json()["total"] == 1

    def test_cross_org_exception_invisible(self, client: TestClient, triaged):
        provision_org(client, "Org B", "admin@b.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        for suffix in ("", "/events", "/notes"):
            resp = client.get(
                f"/api/v1/exceptions/{triaged['exception_id']}{suffix}",
                headers=auth_headers(token_b),
            )
            assert resp.status_code == 404

    def test_auditor_is_read_only(self, client: TestClient, triaged):
        create_org_user(client, triaged["token"], "auditor@acme.dev", "auditor")
        auditor_token = login(client, "auditor@acme.dev", PASSWORD)
        exc_id = triaged["exception_id"]

        assert (
            client.get(
                f"/api/v1/exceptions/{exc_id}",
                headers=auth_headers(auditor_token),
            ).status_code
            == 200
        )
        assert (
            _transition(client, auditor_token, exc_id, "investigating").status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/exceptions/{exc_id}/notes",
                headers=auth_headers(auditor_token),
                json={"body": "auditor note"},
            ).status_code
            == 403
        )
