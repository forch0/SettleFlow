"""Organization isolation tests — cross-tenant reads must be invisible."""

import pytest
from fastapi.testclient import TestClient

from app.tests.helpers import auth_headers, login, provision_org

pytestmark = pytest.mark.integration

PASSWORD = "s3cure-passphrase"


@pytest.fixture
def org_a(client: TestClient) -> dict:
    return provision_org(client, "Org A", "admin@a.dev", PASSWORD)


@pytest.fixture
def org_b(client: TestClient) -> dict:
    return provision_org(client, "Org B", "admin@b.dev", PASSWORD)


class TestUserManagement:
    def test_admin_creates_user_in_own_org(self, client: TestClient, org_a):
        token = login(client, "admin@a.dev", PASSWORD)
        resp = client.post(
            "/api/v1/users",
            headers=auth_headers(token),
            json={"email": "analyst@a.dev", "password": PASSWORD, "role": "analyst"},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["organization_id"] == org_a["organization"]["id"]

    def test_list_scoped_to_org(self, client: TestClient, org_a, org_b):
        token_a = login(client, "admin@a.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        client.post(
            "/api/v1/users",
            headers=auth_headers(token_a),
            json={"email": "u1@a.dev", "password": PASSWORD, "role": "analyst"},
        )
        list_a = client.get("/api/v1/users", headers=auth_headers(token_a)).json()
        list_b = client.get("/api/v1/users", headers=auth_headers(token_b)).json()
        assert list_a["total"] == 2
        assert list_b["total"] == 1

    def test_cross_org_user_read_returns_404(self, client: TestClient, org_a, org_b):
        """Org B must not learn that Org A's user exists."""
        token_a = login(client, "admin@a.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        created = client.post(
            "/api/v1/users",
            headers=auth_headers(token_a),
            json={"email": "u1@a.dev", "password": PASSWORD, "role": "analyst"},
        ).json()
        resp = client.get(f"/api/v1/users/{created['id']}", headers=auth_headers(token_b))
        assert resp.status_code == 404

    def test_cross_org_user_update_returns_404(self, client: TestClient, org_a, org_b):
        token_a = login(client, "admin@a.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        created = client.post(
            "/api/v1/users",
            headers=auth_headers(token_a),
            json={"email": "u1@a.dev", "password": PASSWORD, "role": "analyst"},
        ).json()
        resp = client.patch(
            f"/api/v1/users/{created['id']}",
            headers=auth_headers(token_b),
            json={"is_active": False},
        )
        assert resp.status_code == 404


class TestRbac:
    def test_analyst_cannot_manage_users(self, client: TestClient, org_a):
        admin_token = login(client, "admin@a.dev", PASSWORD)
        client.post(
            "/api/v1/users",
            headers=auth_headers(admin_token),
            json={"email": "analyst@a.dev", "password": PASSWORD, "role": "analyst"},
        )
        analyst_token = login(client, "analyst@a.dev", PASSWORD)
        resp = client.get("/api/v1/users", headers=auth_headers(analyst_token))
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "FORBIDDEN"

    def test_auditor_can_read_audit_but_not_write(self, client: TestClient, org_a):
        admin_token = login(client, "admin@a.dev", PASSWORD)
        client.post(
            "/api/v1/users",
            headers=auth_headers(admin_token),
            json={"email": "auditor@a.dev", "password": PASSWORD, "role": "auditor"},
        )
        auditor_token = login(client, "auditor@a.dev", PASSWORD)
        assert client.get("/api/v1/audit-logs", headers=auth_headers(auditor_token)).status_code == 200
        assert (
            client.post(
                "/api/v1/users",
                headers=auth_headers(auditor_token),
                json={"email": "x@a.dev", "password": PASSWORD, "role": "analyst"},
            ).status_code
            == 403
        )


class TestAuditTrail:
    def test_writes_are_audited(self, client: TestClient, org_a):
        token = login(client, "admin@a.dev", PASSWORD)
        client.post(
            "/api/v1/users",
            headers=auth_headers(token),
            json={"email": "analyst@a.dev", "password": PASSWORD, "role": "analyst"},
        )
        logs = client.get("/api/v1/audit-logs", headers=auth_headers(token)).json()
        actions = {item["action"] for item in logs["items"]}
        assert "user.created" in actions
        assert "auth.login" in actions
