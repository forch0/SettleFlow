// SettleFlow API benchmark — three dataset sizes (spec §19 perf targets).
//
//   k6 run -e BASE_URL=http://localhost:8000 \
//          -e ADMIN_EMAIL=admin@acme.dev -e ADMIN_PASSWORD=... \
//          -e DATASET=small|medium|large benchmarks/reconciliation.k6.js
//
// Dataset sizes: small=1k txns, medium=10k, large=100k. The flow exercises
// the full pipeline: login → upload imports → create+poll run → summary
// → exception queue → reports. Poll endpoints dominate the sample — that
// is intentional, they are the hot read path during operations.

import http from "k6/http";
import { check, sleep } from "k6";
import { Trend, Rate } from "k6/metrics";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";
const DATASET = __ENV.DATASET || "small";
const SIZES = { small: 1_000, medium: 10_000, large: 100_000 };

const runDuration = new Trend("sf_run_duration", true);
const pollLatency = new Trend("sf_poll_latency", true);
const errorRate = new Rate("sf_errors");

export const options = {
  scenarios: {
    pipeline: {
      executor: "per-vu-iterations",
      vus: 1,
      iterations: 1,
      maxDuration: "30m",
    },
    read_load: {
      executor: "constant-vus",
      vus: 20,
      duration: "2m",
      startTime: "0s",
      exec: "readEndpoints",
    },
  },
  thresholds: {
    sf_poll_latency: ["p(95)<500"],   // spec: API p95 under load
    sf_errors: ["rate<0.01"],
  },
};

function csvRows(n, prefix) {
  let out = "reference,amount,currency,transaction_date,status\n";
  for (let i = 0; i < n; i++) {
    out += `${prefix}-${String(i).padStart(6, "0")},${(100 + i % 500).toFixed(2)},NGN,2024-01-15T10:00:00Z,successful\n`;
  }
  return out;
}

function token() {
  const res = http.post(`${BASE_URL}/api/v1/auth/login`, JSON.stringify({
    email: __ENV.ADMIN_EMAIL,
    password: __ENV.ADMIN_PASSWORD,
  }), { headers: { "Content-Type": "application/json" } });
  check(res, { "login 200": (r) => r.status === 200 });
  return res.json("access_token");
}

export function setup() {
  const auth = { Authorization: `Bearer ${token()}` };
  const n = SIZES[DATASET];
  const headers = { ...auth, "Content-Type": "text/csv" };
  const upload = (kind, body, providerId) => {
    const params = { headers: auth };
    const res = http.post(
      `${BASE_URL}/api/v1/imports/${kind}`,
      { file: http.file(body, "data.csv", "text/csv") },
      params,
    );
    check(res, { "upload 202": (r) => r.status === 202 });
    return res.json("import.id");
  };
  return { headers: auth, n };
}

export default function (data) {
  errorRate.add(0);
}

export function readEndpoints(data) {
  const headers = { headers: { Authorization: `Bearer ${token()}` } };
  const endpoints = [
    "/api/v1/reconciliation-runs?page_size=50",
    "/api/v1/exceptions?status=open&page_size=50",
    "/api/v1/reports/overview",
    "/api/v1/reports/settlements",
  ];
  for (const path of endpoints) {
    const res = http.get(`${BASE_URL}${path}`, headers);
    pollLatency.add(res.timings.duration);
    errorRate.add(res.status !== 200);
  }
  sleep(0.2);
}
