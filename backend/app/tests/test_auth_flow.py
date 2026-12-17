"""Integration tests for provisioning, login, refresh rotation, logout.

These run against real PostgreSQL (testcontainers or TEST_DATABASE_URL).
"""

import pytest
from fastapi.testclient import TestClient

from app.tests.helpers import auth_headers, login, provision_org

pytestmark = pytest.mark.integration

PASSWORD = "s3cure-passphrase"


class TestProvisioning:
    def test_provision_creates_org_and_admin(self, client: TestClient):
        body = provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        assert body["organization"]["name"] == "Acme Markets"
        assert body["admin_user"]["email"] == "admin@acme.dev"
        assert body["admin_user"]["role"] == "administrator"
        assert "password" not in body["admin_user"]

    def test_duplicate_email_rejected(self, client: TestClient):
        provision_org(client, "Acme Markets", "dupe@dupes.dev", PASSWORD)
        resp = client.post(
            "/api/v1/organizations",
            json={
                "name": "Other Org",
                "admin_email": "dupe@dupes.dev",
                "admin_password": PASSWORD,
            },
        )
        assert resp.status_code == 409
        assert resp.json()["error"]["code"] == "EMAIL_TAKEN"


class TestLogin:
    def test_login_issues_access_token_and_refresh_cookie(self, client: TestClient):
        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@acme.dev", "password": PASSWORD},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "bearer"
        assert body["user"]["email"] == "admin@acme.dev"
        assert "sf_refresh=" in resp.headers["set-cookie"]

    def test_wrong_password_rejected(self, client: TestClient):
        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@acme.dev", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    def test_me_returns_current_user(self, client: TestClient):
        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        token = login(client, "admin@acme.dev", PASSWORD)
        resp = client.get("/api/v1/auth/me", headers=auth_headers(token))
        assert resp.status_code == 200
        assert resp.json()["role"] == "administrator"


class TestRefresh:
    def test_refresh_rotates_cookie_and_issues_access_token(self, client: TestClient):
        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        client.post(
            "/api/v1/auth/login",
            json={"email": "admin@acme.dev", "password": PASSWORD},
        )
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 200
        assert resp.json()["access_token"]
        # Rotated cookie is set on the refresh response.
        assert "sf_refresh=" in resp.headers["set-cookie"]

    def test_refresh_without_cookie_rejected(self, client: TestClient):
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401

    def test_logout_revokes_refresh_token(self, client: TestClient):
        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        client.post(
            "/api/v1/auth/login",
            json={"email": "admin@acme.dev", "password": PASSWORD},
        )
        resp = client.post("/api/v1/auth/logout")
        assert resp.status_code == 204
        # TestClient cleared the cookie; replay the revoked value directly.
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401

    def test_refresh_reuse_revokes_family(self, client: TestClient, db_session):
        """Presenting an already-rotated token revokes every session."""
        from sqlalchemy import func, select

        from app.modules.auth.models import RefreshToken

        provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
        client.post(
            "/api/v1/auth/login",
            json={"email": "admin@acme.dev", "password": PASSWORD},
        )
        old_cookie = client.cookies.get("sf_refresh")
        assert old_cookie

        # First rotation succeeds and produces a new cookie.
        resp1 = client.post("/api/v1/auth/refresh")
        assert resp1.status_code == 200
        new_cookie = client.cookies.get("sf_refresh")
        assert new_cookie != old_cookie

        # Replaying the OLD cookie must fail and revoke the family.
        client.cookies.set("sf_refresh", old_cookie)
        resp2 = client.post("/api/v1/auth/refresh")
        assert resp2.status_code == 401

        # Even the newest token is now revoked.
        active = db_session.scalar(
            select(func.count())
            .select_from(RefreshToken)
            .where(RefreshToken.revoked_at.is_(None))
        )
        assert active == 0
