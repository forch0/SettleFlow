"""Shared test helpers."""

from fastapi.testclient import TestClient


def provision_org(client: TestClient, name: str, email: str, password: str) -> dict:
    resp = client.post(
        "/api/v1/organizations",
        json={"name": name, "admin_email": email, "admin_password": password},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
