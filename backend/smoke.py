"""End-to-end live smoke test against a running SettleFlow API.

Drives: provision -> login -> provider+rules -> imports -> run -> matches/
exceptions/summary -> triage lifecycle -> period close -> reports -> metrics.
"""

import sys
from datetime import UTC, datetime, timedelta

import httpx

BASE = "http://127.0.0.1:8000"
PASSWORD = "s3cure-passphrase"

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

client = httpx.Client(base_url=BASE, timeout=60)
step = 0


def ok(label: str, cond: bool, detail: str = "") -> None:
    global step
    step += 1
    mark = "PASS" if cond else "FAIL"
    print(f"[{step:02d}] {mark} {label}" + (f" — {detail}" if detail else ""))
    if not cond:
        sys.exit(1)


# --- bootstrap -------------------------------------------------------------
r = client.post("/api/v1/organizations", json={
    "name": f"Smoke Org {datetime.now().timestamp()}",
    "admin_email": "admin@smoke.dev",
    "admin_password": PASSWORD,
})
ok("provision org", r.status_code == 201, r.json().get("reference", ""))

r = client.post("/api/v1/auth/login",
                json={"email": "admin@smoke.dev", "password": PASSWORD})
ok("login", r.status_code == 200)
H = {"Authorization": f"Bearer {r.json()['access_token']}"}

# --- provider + rule version ------------------------------------------------
r = client.post("/api/v1/providers", headers=H,
                json={"name": "PayLocal", "provider_code": "paylocal"})
ok("create provider", r.status_code == 201)
provider_id = r.json()["id"]

r = client.post(f"/api/v1/providers/{provider_id}/versions", headers=H, json={
    "mapping_configuration": {"columns": {
        "reference": "reference", "amount": "amount", "currency": "currency",
        "transaction_date": "transaction_date", "status": "status"}},
    "fee_configuration": {"type": "fixed", "fixed_amount_minor": 5000},
    "effective_from": "2020-01-01T00:00:00Z",
})
ok("provider rule version", r.status_code == 201)

# --- imports ----------------------------------------------------------------
def upload(kind: str, csv: str, pid: str | None = None) -> dict:
    data = {"provider_id": pid} if pid else {}
    r = client.post(f"/api/v1/imports/{kind}", headers=H,
                    files={"file": ("data.csv", csv, "text/csv")}, data=data)
    ok(f"upload {kind}", r.status_code == 202, r.text[:200])
    return r.json()["import"]


internal = upload("internal", INTERNAL_CSV)
provider = upload("provider", PROVIDER_CSV, provider_id)

r = client.get(f"/api/v1/imports/{internal['id']}", headers=H)
ok("internal import processed", r.json()["status"] in
   ("completed", "completed_with_errors"), r.json()["status"])
r = client.get(f"/api/v1/imports/{provider['id']}", headers=H)
ok("provider import processed", r.json()["status"] in
   ("completed", "completed_with_errors"), r.json()["status"])

# --- reconciliation ---------------------------------------------------------
r = client.post("/api/v1/reconciliation-runs", headers=H, json={
    "internal_import_id": internal["id"],
    "provider_import_id": provider["id"],
})
ok("create run", r.status_code == 202, r.json()["run"]["reference"])
run = r.json()["run"]

# inline dispatch ran the job in-request; verify completed
r = client.get(f"/api/v1/reconciliation-runs/{run['id']}", headers=H)
run = r.json()
ok("run completed", run["status"] == "completed",
   f"matched={run['matched_records']} exceptions={run['exception_records']}")

r = client.get(f"/api/v1/reconciliation-runs/{run['id']}/summary", headers=H)
s = r.json()
ok("summary", s["matched_records"] >= 1, str(s["outcomes"]))

r = client.get(f"/api/v1/reconciliation-runs/{run['id']}/matches", headers=H)
matches = r.json()["items"]
ok("matches listed", len(matches) >= 1,
   f"outcomes={[m['outcome'] for m in matches]}")

r = client.get(f"/api/v1/reconciliation-runs/{run['id']}/exceptions", headers=H)
exceptions = r.json()["items"]
ok("exceptions listed", len(exceptions) >= 1,
   f"types={[e['exception_type'] for e in exceptions]}")

# --- exception lifecycle ----------------------------------------------------
exc = exceptions[0]
exc_id = exc["id"]
r = client.post(f"/api/v1/exceptions/{exc_id}/transition", headers=H,
                json={"to_status": "investigating"})
ok("transition investigating", r.status_code == 200)

r = client.post(f"/api/v1/exceptions/{exc_id}/notes", headers=H,
                json={"body": "Smoke note: verifying pipeline."})
ok("add note", r.status_code == 201)

r = client.post(f"/api/v1/exceptions/{exc_id}/resolve", headers=H, json={
    "outcome": "resolved", "category": "other",
    "explanation": "Smoke test resolution.",
})
ok("resolve exception", r.status_code == 201)

r = client.get(f"/api/v1/exceptions/{exc_id}/events", headers=H)
ok("event history", len(r.json()) >= 2,
   str([e["event_type"] for e in r.json()]))

# --- period ------------------------------------------------------------------
now = datetime.now(UTC)
r = client.post("/api/v1/periods", headers=H, json={
    "period_name": "Smoke Period",
    "starts_at": (now - timedelta(days=1)).isoformat(),
    "ends_at": (now + timedelta(days=30)).isoformat(),
})
ok("create period", r.status_code == 201, r.json().get("reference", ""))
period_id = r.json()["id"]

r = client.post(f"/api/v1/periods/{period_id}/close", headers=H,
                json={"accept_outstanding_reason": "smoke sweep"})
ok("close period", r.status_code == 200, r.json()["status"])
ok("close summary snapshot", r.json()["close_summary"] is not None,
   str(r.json()["close_summary"]))

# --- reports + metrics -------------------------------------------------------
for name in ("overview", "reconciliation", "exceptions", "settlements"):
    r = client.get(f"/api/v1/reports/{name}", headers=H)
    ok(f"report {name}", r.status_code == 200, str(r.json())[:90])

r = client.get("/metrics")
ok("prometheus metrics", r.status_code == 200
   and "settleflow_http_requests_total" in r.text)

# --- rerun -------------------------------------------------------------------
r = client.post(f"/api/v1/reconciliation-runs/{run['id']}/rerun", headers=H)
ok("rerun mints new run", r.status_code == 202
   and r.json()["id"] != run["id"])

print(f"\nAll {step} smoke checks passed.")
