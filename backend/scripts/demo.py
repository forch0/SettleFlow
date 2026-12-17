"""Demo driver: pushes sample-data/ through the live API and verifies
every outcome in expected.json.

Usage:
    SETTLEFLOW_DISPATCH_MODE=inline uvicorn app.main:app --port 8000
    python scripts/demo.py [--data sample-data] [--base http://127.0.0.1:8000]
"""

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

PASSWORD = "s3cure-passphrase"

step = 0
failures: list[str] = []


def check(label: str, cond: bool, detail: str = "") -> None:
    global step
    step += 1
    mark = "PASS" if cond else "FAIL"
    print(f"[{step:02d}] {mark} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        failures.append(label)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("sample-data"))
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    expected = json.loads((args.data / "expected.json").read_text())
    client = httpx.Client(base_url=args.base, timeout=120)

    # --- bootstrap ------------------------------------------------------
    email = f"demo+{datetime.now(UTC).timestamp()}@acme.dev"
    r = client.post("/api/v1/organizations", json={
        "name": f"Demo Org {datetime.now(UTC).date()}",
        "admin_email": email,
        "admin_password": PASSWORD,
    })
    check("provision org", r.status_code == 201, r.json().get("reference", ""))

    r = client.post("/api/v1/auth/login",
                    json={"email": email, "password": PASSWORD})
    check("login", r.status_code == 200)
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # --- provider + rule version ----------------------------------------
    r = client.post("/api/v1/providers", headers=headers,
                    json={"name": "PayLocal", "provider_code": "paylocal"})
    check("create provider", r.status_code == 201)
    provider_id = r.json()["id"]

    r = client.post(f"/api/v1/providers/{provider_id}/versions",
                    headers=headers, json={
        "mapping_configuration": {
            "columns": {
                "reference": "reference", "amount": "amount",
                "currency": "currency",
                "transaction_date": "transaction_date", "status": "status",
                "provider_reference": "provider_reference",
                "settlement_batch_reference": "settlement_batch_reference",
            },
            "reference_aliases": expected["required_alias_rules"],
        },
        "fee_configuration": expected["fee_rule"],
        "effective_from": "2020-01-01T00:00:00Z",
    })
    check("provider rule version", r.status_code == 201)

    # --- imports ---------------------------------------------------------
    def upload(kind: str, csv_path: Path, pid: str | None = None) -> dict:
        data = {"provider_id": pid} if pid else {}
        r = client.post(
            f"/api/v1/imports/{kind}", headers=headers,
            files={"file": (csv_path.name, csv_path.read_bytes(), "text/csv")},
            data=data)
        check(f"upload {kind}", r.status_code == 202, r.text[:150])
        return r.json()["import"]

    internal = upload("internal", args.data / "internal.csv")
    provider = upload("provider", args.data / "provider.csv", provider_id)

    for name, imp in (("internal", internal), ("provider", provider)):
        r = client.get(f"/api/v1/imports/{imp['id']}", headers=headers)
        check(f"{name} import processed",
              r.json()["status"] in ("completed", "completed_with_errors"),
              r.json()["status"])

    # --- reconciliation --------------------------------------------------
    r = client.post("/api/v1/reconciliation-runs", headers=headers, json={
        "internal_import_id": internal["id"],
        "provider_import_id": provider["id"],
    })
    check("create run", r.status_code == 202, r.json()["run"]["reference"])
    run_id = r.json()["run"]["id"]

    r = client.get(f"/api/v1/reconciliation-runs/{run_id}", headers=headers)
    run = r.json()
    check("run completed", run["status"] == "completed",
          f"matched={run['matched_records']} "
          f"exceptions={run['exception_records']}")

    # --- expected-outcome verification ------------------------------------
    r = client.get(f"/api/v1/reconciliation-runs/{run_id}/matches",
                   headers=headers)
    matches = r.json()["items"]
    outcomes = Counter(m["outcome"] for m in matches)
    expected_matches = expected["matches"]
    check("match outcomes",
          outcomes == Counter(expected_matches),
          f"actual={dict(outcomes)} expected={expected_matches}")

    r = client.get(f"/api/v1/reconciliation-runs/{run_id}/exceptions",
                   headers=headers)
    exc_types = Counter(e["exception_type"] for e in r.json()["items"])
    expected_types = Counter(e["exception_type"]
                             for e in expected["exceptions"])
    check("exception types",
          exc_types == expected_types,
          f"actual={dict(exc_types)} expected={dict(expected_types)}")

    # alias evidence: prove the strip_prefix rule fired
    alias_hit = any("strip_pl" in json.dumps(m.get("evidence") or {})
                    for m in matches)
    check("alias rule evidence", alias_hit)

    r = client.get(f"/api/v1/reconciliation-runs/{run_id}/summary",
                   headers=headers)
    check("run summary", r.status_code == 200, str(r.json())[:120])

    print()
    if failures:
        print(f"{len(failures)} FAILED: {failures}")
        return 1
    print(f"All {step} demo checks passed — outcomes match expected.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
