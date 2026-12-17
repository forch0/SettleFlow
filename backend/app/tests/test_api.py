"""API-level tests: health, error envelope, request ids."""

from fastapi.testclient import TestClient


def test_health(client: TestClient):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_request_id_returned(client: TestClient):
    resp = client.get("/healthz", headers={"X-Request-ID": "test-req-1"})
    assert resp.headers["X-Request-ID"] == "test-req-1"


def test_validation_error_envelope(client: TestClient):
    resp = client.post("/api/v1/auth/login", json={"email": "not-an-email"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "errors" in body["error"]["details"]
    assert "request_id" in body["error"]


def test_unauthenticated_me(client: TestClient):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"
