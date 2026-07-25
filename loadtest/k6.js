// Run: k6 run -e BASE_URL=http://localhost:8080 -e USERNAME=admin -e PASSWORD=admin12345 loadtest/k6.js
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://localhost:8080";

export const options = {
  scenarios: {
    // The SPA polls these endpoints every few seconds per open tab.
    polling: { executor: "constant-vus", vus: 20, duration: "1m", exec: "polling" },
    // A few operators triggering batches and reading results.
    operators: { executor: "constant-arrival-rate", rate: 2, timeUnit: "1s", duration: "1m", preAllocatedVUs: 5, exec: "operator" },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{scenario:polling}": ["p(95)<400"],
  },
};

export function setup() {
  const res = http.post(`${BASE}/api/v1/auth/token/`, JSON.stringify({ username: __ENV.USERNAME || "admin", password: __ENV.PASSWORD || "admin12345" }), { headers: { "Content-Type": "application/json" } });
  return { token: res.json("access") };
}

const auth = (data) => ({ headers: { Authorization: `Bearer ${data.token}` } });

export function polling(data) {
  for (const path of ["/api/v1/ops/metrics/", "/api/v1/crm/incidents/", "/api/v1/catalog/products/"]) {
    check(http.get(`${BASE}${path}`, auth(data)), { ok: (r) => r.status === 200 || r.status === 304 });
  }
  sleep(5);
}

export function operator(data) {
  check(http.get(`${BASE}/api/v1/catalog/products/?search=Dell`, auth(data)), { ok: (r) => r.status === 200 });
  check(http.get(`${BASE}/api/v1/scrapers/runs/`, auth(data)), { ok: (r) => r.status === 200 });
}
