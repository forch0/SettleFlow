"""Integration tests: run creation, execution, results, lifecycle."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.exceptions.models import ReconciliationException
from app.modules.reconciliation.models import ReconciliationMatch, ReconciliationRun
from app.tests.helpers import (
    PASSWORD,
    admin_token,
    auth_headers,
    create_run,
    execute_run,
    import_csv,
    login,
    make_provider,
    provision_org,
)

pytestmark = pytest.mark.integration

# Dates are far in the past so unmatched successful records are always past
# the settlement grace window regardless of when the suite runs.
INTERNAL_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-001,25000.00,NGN,2020-12-10T10:30:00Z,successful\n"
    "TXN-002,1500.50,USD,2020-12-10T11:00:00Z,successful\n"
    "TXN-003,45000,NGN,2020-12-11T09:15:00Z,successful\n"
    "TXN-004,100,NGN,2020-12-11T10:00:00Z,failed\n"
)

PROVIDER_CSV = (
    "reference,amount,currency,transaction_date,status\n"
    "TXN-001,25000.00,NGN,2020-12-10T10:30:00Z,successful\n"
    "TXN-002,1600.00,USD,2020-12-10T11:00:00Z,successful\n"
    "PRV-ORPHAN,777.00,NGN,2020-12-12T08:00:00Z,successful\n"
)


@pytest.fixture
def prepared(client: TestClient, db_session: Session) -> dict:
    """A processed internal import + provider import ready to reconcile."""
    token = admin_token(client)
    provider_id = make_provider(client, token)
    internal = import_csv(
        client, db_session, token, INTERNAL_CSV.encode(), "internal"
    )
    provider = import_csv(
        client, db_session, token, PROVIDER_CSV.encode(), "provider", provider_id
    )
    return {"token": token, "internal": internal, "provider": provider}


class TestRunLifecycle:
    def test_run_executes_and_produces_evidence(
        self, client: TestClient, db_session: Session, prepared
    ):
        body = create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        assert body["run"]["reference"].startswith("RUN-")

        outcome = execute_run(db_session, run_id)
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
        body = create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        execute_run(db_session, run_id)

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
        first = create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
            idem_key="run-key-1",
        )
        second = create_run(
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
        body = create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        execute_run(db_session, body["run"]["id"])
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
        body = create_run(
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
        body = create_run(
            client, prepared["token"],
            prepared["internal"]["id"], prepared["provider"]["id"],
        )
        run_id = body["run"]["id"]
        execute_run(db_session, run_id)
        outcome = execute_run(db_session, run_id)  # second claim on finished job
        assert outcome == "already_claimed"

        matches = db_session.scalar(
            select(func.count())
            .select_from(ReconciliationMatch)
            .where(ReconciliationMatch.reconciliation_run_id == uuid.UUID(run_id))
        )
        assert matches == 2


class TestRuleConfigurationPropagation:
    """API-declared fee + alias config must reach the engine through the
    run snapshot — the demo fixture caught a schema/engine field-name
    drift that silently disabled both."""

    def test_fee_and_alias_rules_reach_engine(
        self, client: TestClient, db_session: Session
    ):
        token = admin_token(client)
        provider_id = make_provider(
            client, token,
            fee_configuration={
                "type": "fixed", "fixed_amount_minor": 5_000,
            },
            reference_aliases=[{
                "id": "strip_pl", "field": "provider_reference",
                "transform": "strip_prefix", "argument": "PL-",
            }],
            extra_columns={"provider_reference": "provider_reference"},
        )
        internal = import_csv(
            client, db_session, token,
            (
                b"reference,amount,currency,transaction_date,status\n"
                b"TXN-FEE,25000.00,NGN,2020-12-01T10:00:00Z,successful\n"
                b"TXN-ALS,500.00,NGN,2020-12-01T11:00:00Z,successful\n"
            ),
            "internal",
        )
        provider = import_csv(
            client, db_session, token,
            (
                b"reference,amount,currency,transaction_date,status,"
                b"provider_reference\n"
                b"TXN-FEE,24950.00,NGN,2020-12-01T10:00:00Z,successful,\n"
                b"PL-TXN-ALS,500.00,NGN,2020-12-01T11:00:00Z,successful,"
                b"PL-TXN-ALS\n"
            ),
            "provider", provider_id,
        )
        body = create_run(
            client, token, internal["id"], provider["id"]
        )
        execute_run(db_session, body["run"]["id"])

        run_id = uuid.UUID(body["run"]["id"])
        matches = db_session.scalars(
            select(ReconciliationMatch).where(
                ReconciliationMatch.reconciliation_run_id == run_id
            )
        ).all()
        # fee rule explains the ₦50 deduction; alias rule resolves the
        # provider's PL- prefix — both only work if the snapshot carried
        # the config through.
        assert sorted(m.outcome for m in matches) == [
            "exact_match", "fee_adjusted_match",
        ]
        alias_match = next(m for m in matches if m.outcome == "exact_match")
        assert "strip_pl" in json.dumps(alias_match.evidence)

        run = db_session.get(ReconciliationRun, run_id)
        assert run is not None
        snapshot = run.rule_snapshot or {}
        assert snapshot["fee_configuration"]["fixed_amount_minor"] == 5_000
        assert snapshot["reference_aliases"][0]["id"] == "strip_pl"
