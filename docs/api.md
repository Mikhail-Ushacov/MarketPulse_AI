# API notes

Reference with request and response schemas: `/api/docs/` (OpenAPI at `/api/schema/`).

## Authentication

- **People**: `POST /api/v1/auth/token/` returns a JWT pair. Send `Authorization: Bearer <access>`.
  Roles: `ADMIN`, `OPERATOR`, and a read-only `VIEWER` used by the demo login.
- **Services**: create a key under *API keys*. Send it as `X-API-Key: mpk_<prefix>_<secret>`.
  Only a SHA-256 hash is stored, and the full key is shown once. A key carries scopes
  (`catalog:read`, `catalog:write`, `scrapes:write`, `incidents:read`, `exports:read`),
  an optional expiry and its own requests-per-minute limit.
- **Second factor**: once an authenticator is enrolled (`/api/v1/auth/2fa/`: `POST` to start,
  `PUT {code}` to confirm and receive eight recovery codes, `DELETE {code}` to turn off), the
  token endpoint also needs `otp`. Without it the response is `401` with code `OTP_REQUIRED`.
  A TOTP time step is accepted once, and each recovery code works once.
- **Sessions**: `GET /api/v1/auth/sessions/` lists the caller's live refresh tokens;
  `DELETE /api/v1/auth/sessions/<id>/` blacklists one.
- **Watchlist**: `/api/v1/catalog/watchlist/` is a per-user list of SKUs with a
  `threshold_pct`. `triggered` turns true when the cheapest active listing is at least that
  far below our price.

## Errors

Errors use `application/problem+json` (RFC 9457):

```json
{
  "type": "urn:marketpulse:problem:validation-error",
  "title": "Validation failed",
  "status": 400,
  "detail": "Validation failed.",
  "code": "VALIDATION_ERROR",
  "request_id": "5f1c...",
  "errors": [{"field": "new_price", "message": "Ensure this value is greater than 0."}]
}
```

`request_id` matches the `X-Request-ID` response header and the log lines of that request.
An integration without credentials answers `503`; a failed upstream call answers `502`.

## Idempotency

Send `Idempotency-Key: <uuid>` on price proposals and scrape triggers. Repeating the request
with the same body returns the stored response; reusing the key with a different body returns `422`.

## Conditional requests

`/api/v1/ops/metrics/` and batch detail return an `ETag`. Send `If-None-Match` and
an unchanged resource answers `304`.

## Verifying webhooks

Each delivery has these headers:

| Header | Meaning |
| --- | --- |
| `X-MarketPulse-Event` | event name, e.g. `product.price_changed` |
| `X-MarketPulse-Delivery` | unique delivery id |
| `X-MarketPulse-Timestamp` | Unix seconds |
| `X-MarketPulse-Signature` | `sha256=<hex>` of `HMAC(secret, "<timestamp>.<raw body>")` |

During a secret rotation the signature header contains two comma-separated signatures; accept
the delivery if either matches. Reject timestamps older than 5 minutes to stop replays.

```python
import hashlib, hmac, time

def verify(secret: str, headers: dict, body: bytes, tolerance: int = 300) -> bool:
    ts = headers["X-MarketPulse-Timestamp"]
    if abs(time.time() - int(ts)) > tolerance:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s.strip()) for s in headers["X-MarketPulse-Signature"].split(","))
```

The sandbox receiver at *Webhook sink* runs the same check and shows the result per delivery.

## Prometheus

`GET /metrics` needs `Authorization: Bearer $METRICS_TOKEN`. When `METRICS_TOKEN` is unset the
endpoint is `404` outside `DEBUG`.
