"""Shared test helpers."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.workers.models import Job

PASSWORD = "s3cure-passphrase"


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


def admin_token(client: TestClient, org: str = "Acme Markets") -> str:
    provision_org(client, org, "admin@acme.dev", PASSWORD)
    return login(client, "admin@acme.dev", PASSWORD)


def make_provider(
    client: TestClient,
    token: str,
    code: str = "paylocal",
    fee_configuration: dict | None = None,
    reference_aliases: list[dict] | None = None,
    extra_columns: dict[str, str] | None = None,
) -> str:
    resp = client.post(
        "/api/v1/providers",
        headers=auth_headers(token),
        json={"name": "PayLocal", "provider_code": code},
    )
    assert resp.status_code == 201, resp.text
    provider_id = resp.json()["id"]
    columns = {
        "reference": "reference",
        "amount": "amount",
        "currency": "currency",
        "transaction_date": "transaction_date",
        "status": "status",
        **(extra_columns or {}),
    }
    resp = client.post(
        f"/api/v1/providers/{provider_id}/versions",
        headers=auth_headers(token),
        json={
            "mapping_configuration": {
                "columns": columns,
                "reference_aliases": reference_aliases or [],
            },
            "fee_configuration": fee_configuration,
            "effective_from": "2020-01-01T00:00:00Z",
        },
    )
    assert resp.status_code == 201, resp.text
    return provider_id


def import_csv(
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
        select(Job).where(
            Job.kind == "import.process", Job.resource_id == imp["id"]
        )
    )
    assert job is not None
    from app.modules.imports.processing import process_import_job

    process_import_job(db_session, job.id)
    return imp


def create_run(
    client: TestClient,
    token: str,
    internal_id: str,
    provider_id: str,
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


def execute_run(db_session: Session, run_id: str) -> str:
    job = db_session.scalar(
        select(Job).where(
            Job.kind == "reconciliation.execute", Job.resource_id == run_id
        )
    )
    assert job is not None
    from app.modules.reconciliation.processing import process_run_job

    return process_run_job(db_session, job.id)


def create_org_user(
    client: TestClient, token: str, email: str, role: str
) -> dict:
    resp = client.post(
        "/api/v1/users",
        headers=auth_headers(token),
        json={"email": email, "password": PASSWORD, "role": role},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()
