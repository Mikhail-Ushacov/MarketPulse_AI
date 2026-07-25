# 0005. RFC 9457 problem details for every error

**Status:** accepted

## Context
Views were building ad-hoc 502/503 responses, so clients could not rely on an error shape.

## Decision
Business failures are `DomainError` subclasses with a status, a stable `code` and a title. One
DRF exception handler renders them, and validation errors, as `application/problem+json` with
`request_id` and per-field `errors`. Views contain no try/except for response shaping.

## Consequences
The frontend has one `ApiError` type and maps `errors[]` onto form fields. The request id in
the body matches `X-Request-ID` and the log lines.

---

**Рішення.** Усі помилки — `application/problem+json` з `code`, `request_id` та `errors[]`;
вʼюхи не формують відповіді вручну.
