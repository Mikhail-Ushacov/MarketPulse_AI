"""Domain error base class and the RFC 9457 (problem+json) DRF exception handler."""

from __future__ import annotations

from typing import Any

from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from apps.common.request_context import get_request_id

PROBLEM_CONTENT_TYPE = "application/problem+json"


class DomainError(Exception):
    """Business-rule failure that maps to a specific HTTP status.

    Subclasses set `status_code`, `code` and `title`; `extra` is merged into the
    problem document as extension members (RFC 9457 section 3.2).
    """

    status_code = 400
    code = "DOMAIN_ERROR"
    title = "Request could not be processed"

    def __init__(self, detail: str | None = None, *, extra: dict[str, Any] | None = None) -> None:
        super().__init__(detail or self.title)
        self.detail = detail or self.title
        self.extra = extra or {}


def _flatten_errors(data: Any, prefix: str = "") -> list[dict[str, str]]:
    """Turn nested DRF validation output into a flat `[{field, message}]` list."""
    flat: list[dict[str, str]] = []
    if isinstance(data, dict):
        for key, value in data.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            flat.extend(_flatten_errors(value, path))
    elif isinstance(data, list):
        for index, item in enumerate(data):
            if isinstance(item, dict | list):
                flat.extend(_flatten_errors(item, f"{prefix}[{index}]" if prefix else str(index)))
            else:
                flat.append({"field": prefix or "non_field_errors", "message": str(item)})
    else:
        flat.append({"field": prefix or "non_field_errors", "message": str(data)})
    return flat


_DRF_CODES: dict[type[Exception], tuple[str, str]] = {
    drf_exceptions.ValidationError: ("VALIDATION_ERROR", "Validation failed"),
    drf_exceptions.NotAuthenticated: ("NOT_AUTHENTICATED", "Authentication required"),
    drf_exceptions.AuthenticationFailed: ("AUTHENTICATION_FAILED", "Authentication failed"),
    drf_exceptions.PermissionDenied: ("PERMISSION_DENIED", "Permission denied"),
    drf_exceptions.NotFound: ("NOT_FOUND", "Resource not found"),
    drf_exceptions.MethodNotAllowed: ("METHOD_NOT_ALLOWED", "Method not allowed"),
    drf_exceptions.Throttled: ("THROTTLED", "Too many requests"),
    drf_exceptions.ParseError: ("PARSE_ERROR", "Malformed request"),
}


def _problem_body(
    *, status: int, code: str, title: str, detail: str, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": f"urn:marketpulse:problem:{code.lower().replace('_', '-')}",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "request_id": get_request_id(),
    }
    if extra:
        body.update(extra)
    return body


def problem_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF `EXCEPTION_HANDLER`: every API error leaves as an RFC 9457 problem document."""
    if isinstance(exc, DomainError):
        return Response(
            _problem_body(
                status=exc.status_code,
                code=exc.code,
                title=exc.title,
                detail=exc.detail,
                extra=exc.extra,
            ),
            status=exc.status_code,
            content_type=PROBLEM_CONTENT_TYPE,
        )

    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    code, title = "ERROR", "Request failed"
    for exc_type, (known_code, known_title) in _DRF_CODES.items():
        if isinstance(exc, exc_type):
            code, title = known_code, known_title
            break

    raw = response.data
    extra: dict[str, Any] = {}
    if isinstance(exc, drf_exceptions.ValidationError):
        extra["errors"] = _flatten_errors(raw)
        detail = "One or more fields are invalid."
    elif isinstance(raw, dict) and "detail" in raw:
        detail = str(raw["detail"])
    else:
        detail = str(raw)

    wait = getattr(exc, "wait", None)
    if isinstance(exc, drf_exceptions.Throttled) and wait is not None:
        extra["retry_after"] = int(wait)

    response.data = _problem_body(
        status=response.status_code, code=code, title=title, detail=detail, extra=extra
    )
    response.content_type = PROBLEM_CONTENT_TYPE
    return response
