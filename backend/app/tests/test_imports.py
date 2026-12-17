"""Integration tests for the import pipeline.

Uploads go through the real API; processing is driven directly through
``process_import_job`` (the same function the Celery task wraps) so tests
run inside the rolled-back outer transaction and need no Redis/worker.
"""

import io
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.imports.models import Import, ImportStatus
from app.modules.imports.processing import process_import_job
from app.modules.transactions.models import Transaction
from app.tests.helpers import auth_headers, login, provision_org
from app.workers.models import Job, JobStatus

pytestmark = pytest.mark.integration

PASSWORD = "s3cure-passphrase"

GOOD_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-001,25000.00,NGN,2026-12-10T10:30:00Z,successful\n"
    "TXN-002,1500.50,USD,2026-12-10T11:00:00Z,successful\n"
    "TXN-003,45000,NGN,2026-12-11T09:15:00Z,pending\n"
)

BAD_ROWS_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-010,25000.00,NGN,2026-12-10T10:30:00Z,successful\n"
    ",25000.00,NGN,2026-12-10T10:30:00Z,successful\n"  # missing reference
    "TXN-012,not-a-number,NGN,2026-12-10T10:30:00Z,successful\n"  # bad amount
    "TXN-013,100,XXX,2026-12-10T10:30:00Z,successful\n"  # bad currency
    "TXN-014,100,NGN,not-a-date,successful\n"  # bad date
    "TXN-015,100,NGN,2026-12-10T10:30:00Z,weird-status\n"  # bad status
)

DUPE_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-020,100.00,NGN,2026-12-10T10:30:00Z,successful\n"
    "TXN-020,100.00,NGN,2026-12-10T10:30:00Z,successful\n"
)


def _token(client: TestClient) -> str:
    provision_org(client, "Acme Markets", "admin@acme.dev", PASSWORD)
    return login(client, "admin@acme.dev", PASSWORD)


def _upload(
    client: TestClient, token: str, content: bytes, filename: str = "txns.csv"
) -> dict:
    resp = client.post(
        "/api/v1/imports/internal",
        headers=auth_headers(token),
        files={"file": (filename, content, "text/csv")},
    )
    assert resp.status_code == 202, resp.text
    return resp.json()


def _get_import(db_session: Session, import_id: uuid.UUID | str) -> Import:
    record = db_session.get(Import, uuid.UUID(str(import_id)))
    assert record is not None
    return record


def _process(db_session: Session, import_id: uuid.UUID | str) -> str:
    job = db_session.scalar(
        select(Job).where(
            Job.kind == "import.process", Job.resource_id == str(import_id)
        )
    )
    assert job is not None
    return process_import_job(db_session, job.id)


class TestUpload:
    def test_upload_creates_pending_import_and_job(
        self, client: TestClient, db_session: Session
    ):
        token = _token(client)
        body = _upload(client, token, GOOD_CSV.encode())
        imp = body["import"]
        assert imp["status"] == "pending"
        assert imp["reference"].startswith("IMP-")
        assert imp["import_type"] == "internal"
        assert body["deduplicated"] is False

        job = db_session.scalar(
            select(Job).where(Job.resource_id == imp["id"])
        )
        assert job is not None
        assert job.kind == "import.process"
        assert job.status == JobStatus.PENDING.value

    def test_identical_reupload_dedupes(self, client: TestClient):
        token = _token(client)
        first = _upload(client, token, GOOD_CSV.encode())
        second = _upload(client, token, GOOD_CSV.encode())
        assert second["deduplicated"] is True
        assert second["import"]["id"] == first["import"]["id"]

    def test_different_file_creates_new_import(self, client: TestClient):
        token = _token(client)
        first = _upload(client, token, GOOD_CSV.encode())
        second = _upload(client, token, DUPE_CSV.encode())
        assert second["import"]["id"] != first["import"]["id"]

    def test_bad_extension_rejected(self, client: TestClient):
        token = _token(client)
        resp = client.post(
            "/api/v1/imports/internal",
            headers=auth_headers(token),
            files={"file": ("dump.exe", b"mz", "application/octet-stream")},
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "INVALID_FILE_TYPE"

    def test_auditor_cannot_upload(self, client: TestClient):
        token = _token(client)
        client.post(
            "/api/v1/users",
            headers=auth_headers(token),
            json={"email": "aud@acme.dev", "password": PASSWORD, "role": "auditor"},
        )
        auditor = login(client, "aud@acme.dev", PASSWORD)
        resp = client.post(
            "/api/v1/imports/internal",
            headers=auth_headers(auditor),
            files={"file": ("txns.csv", GOOD_CSV.encode(), "text/csv")},
        )
        assert resp.status_code == 403


class TestProcessing:
    def test_clean_file(self, client: TestClient, db_session: Session):
        token = _token(client)
        imp = _upload(client, token, GOOD_CSV.encode())["import"]
        outcome = _process(db_session, imp["id"])
        assert outcome == "done"

        record = _get_import(db_session, imp["id"])
        assert record.status == ImportStatus.COMPLETED.value
        assert record.total_records == 3
        assert record.accepted_records == 3
        assert record.rejected_records == 0

        txns = db_session.scalars(
            select(Transaction).where(Transaction.import_id == record.id)
        ).all()
        assert len(txns) == 3
        by_ref = {t.external_reference: t for t in txns}
        assert by_ref["TXN-001"].amount_minor == 2_500_000
        assert by_ref["TXN-001"].currency == "NGN"
        assert by_ref["TXN-002"].amount_minor == 150_050  # USD minor units
        assert by_ref["TXN-003"].transaction_status == "pending"
        assert all(t.original_data for t in txns)

    def test_bad_rows_recorded_as_errors(
        self, client: TestClient, db_session: Session
    ):
        token = _token(client)
        imp = _upload(client, token, BAD_ROWS_CSV.encode())["import"]
        _process(db_session, imp["id"])

        record = _get_import(db_session, imp["id"])
        assert record.status == ImportStatus.COMPLETED_WITH_ERRORS.value
        assert record.total_records == 6
        assert record.accepted_records == 1
        assert record.rejected_records == 5

        resp = client.get(
            f"/api/v1/imports/{imp['id']}/errors", headers=auth_headers(token)
        )
        codes = {e["error_code"] for e in resp.json()["items"]}
        assert "MISSING_REQUIRED" in codes
        assert "INVALID_AMOUNT" in codes
        assert "INVALID_CURRENCY" in codes
        assert "INVALID_DATE" in codes
        assert "INVALID_STATUS" in codes

    def test_intra_file_duplicates_flagged(
        self, client: TestClient, db_session: Session
    ):
        token = _token(client)
        imp = _upload(client, token, DUPE_CSV.encode())["import"]
        _process(db_session, imp["id"])

        record = _get_import(db_session, imp["id"])
        assert record.accepted_records == 1
        assert record.duplicate_records == 1

        txns = db_session.scalars(
            select(Transaction).where(Transaction.import_id == record.id)
        ).all()
        dupes = [t for t in txns if t.is_duplicate]
        assert len(dupes) == 1
        assert dupes[0].duplicate_of_id is not None

    def test_cross_import_duplicate_flagged(
        self, client: TestClient, db_session: Session
    ):
        token = _token(client)
        first = _upload(client, token, GOOD_CSV.encode())["import"]
        _process(db_session, first["id"])

        overlap = (
            "reference,amount,currency,transaction_date,status\n"
            "TXN-001,25000.00,NGN,2026-12-10T10:30:00Z,successful\n"
            "TXN-999,999.99,NGN,2026-12-12T10:30:00Z,successful\n"
        )
        second = _upload(client, token, overlap.encode())["import"]
        _process(db_session, second["id"])

        record = _get_import(db_session, second["id"])
        assert record.accepted_records == 1
        assert record.duplicate_records == 1

        # The overlapping row is persisted flagged as a duplicate — only one
        # non-duplicate identity row may exist for the reference.
        unique_total = db_session.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(
                Transaction.external_reference == "TXN-001",
                Transaction.is_duplicate.is_(False),
            )
        )
        assert unique_total == 1

        original = db_session.scalar(
            select(Transaction).where(
                Transaction.external_reference == "TXN-001",
                Transaction.is_duplicate.is_(False),
            )
        )
        dupe = db_session.scalar(
            select(Transaction).where(
                Transaction.external_reference == "TXN-001",
                Transaction.is_duplicate.is_(True),
            )
        )
        assert original is not None and dupe is not None
        assert dupe.duplicate_of_id == original.id

    def test_reprocessing_is_noop(self, client: TestClient, db_session: Session):
        """A second claim of a finished job exits without touching records."""
        token = _token(client)
        imp = _upload(client, token, GOOD_CSV.encode())["import"]
        _process(db_session, imp["id"])

        job = db_session.scalar(
            select(Job).where(Job.resource_id == imp["id"])
        )
        assert job is not None
        outcome = process_import_job(db_session, job.id)
        assert outcome == "already_claimed"

        count = db_session.scalar(
            select(func.count())
            .select_from(Transaction)
            .where(Transaction.import_id == uuid.UUID(imp["id"]))
        )
        assert count == 3

    def test_xlsx_file(self, client: TestClient, db_session: Session):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(["reference", "amount", "currency", "transaction_date", "status"])
        ws.append(["TXN-X1", "99.99", "NGN", "2026-12-10T10:30:00Z", "successful"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)

        token = _token(client)
        imp = _upload(client, token, buf.read(), filename="txns.xlsx")["import"]
        outcome = _process(db_session, imp["id"])
        assert outcome == "done"

        record = _get_import(db_session, imp["id"])
        assert record.accepted_records == 1


class TestProviderImport:
    def _make_provider(
        self, client: TestClient, token: str, with_mapping: bool = True
    ) -> str:
        resp = client.post(
            "/api/v1/providers",
            headers=auth_headers(token),
            json={"name": "PayLocal", "provider_code": "paylocal"},
        )
        assert resp.status_code == 201, resp.text
        provider_id = resp.json()["id"]
        if with_mapping:
            resp = client.post(
                f"/api/v1/providers/{provider_id}/versions",
                headers=auth_headers(token),
                json={
                    "mapping_configuration": {
                        "columns": {
                            "reference": "txn_ref",
                            "amount": "amt",
                            "currency": "ccy",
                            "transaction_date": "created_at",
                            "status": "state",
                        },
                        "status_map": {"done": "successful"},
                    },
                    "effective_from": "2026-01-01T00:00:00Z",
                },
            )
            assert resp.status_code == 201, resp.text
        return provider_id

    PROVIDER_CSV = (
        "txn_ref,amt,ccy,created_at,state\n"
        "PRV-001,24500.00,NGN,2026-12-10T10:30:00Z,done\n"
        "PRV-002,100.00,USD,2026-12-10T11:00:00Z,done\n"
    )

    def test_provider_mapping_applied(
        self, client: TestClient, db_session: Session
    ):
        token = _token(client)
        provider_id = self._make_provider(client, token)
        resp = client.post(
            "/api/v1/imports/provider",
            headers=auth_headers(token),
            files={"file": ("settlement.csv", self.PROVIDER_CSV.encode(), "text/csv")},
            data={"provider_id": provider_id},
        )
        assert resp.status_code == 202, resp.text
        imp = resp.json()["import"]
        assert imp["provider_id"] == provider_id

        _process(db_session, imp["id"])
        txns = db_session.scalars(
            select(Transaction).where(
                Transaction.import_id == uuid.UUID(imp["id"])
            )
        ).all()
        assert len(txns) == 2
        assert all(t.source == "provider" for t in txns)
        assert all(t.provider_id == uuid.UUID(provider_id) for t in txns)
        # status_map mapped "done" -> "successful"
        assert all(t.transaction_status == "successful" for t in txns)

    def test_no_active_mapping_rejected(self, client: TestClient):
        token = _token(client)
        provider_id = self._make_provider(client, token, with_mapping=False)
        resp = client.post(
            "/api/v1/imports/provider",
            headers=auth_headers(token),
            files={"file": ("settlement.csv", self.PROVIDER_CSV.encode(), "text/csv")},
            data={"provider_id": provider_id},
        )
        assert resp.status_code == 422
        assert resp.json()["error"]["code"] == "NO_ACTIVE_MAPPING"

    def test_cross_org_provider_invisible(
        self, client: TestClient, db_session: Session
    ):
        token_a = _token(client)
        provision_org(client, "Org B", "admin@b.dev", PASSWORD)
        token_b = login(client, "admin@b.dev", PASSWORD)
        provider_id = self._make_provider(client, token_b)

        resp = client.post(
            "/api/v1/imports/provider",
            headers=auth_headers(token_a),
            files={"file": ("x.csv", self.PROVIDER_CSV.encode(), "text/csv")},
            data={"provider_id": provider_id},
        )
        assert resp.status_code == 404
