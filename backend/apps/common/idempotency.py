"""`Idempotency-Key` support for unsafe POST endpoints.

A client that retries after a timeout must not create a second batch or apply a price
twice. The first successful response is stored per (caller, route, key) and replayed.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Callable
from datetime import timedelta
from functools import wraps
from typing import Any

from django.db import IntegrityError
from django.utils import timezone
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.audit import actor_identity
from apps.common.exceptions import DomainError
from apps.common.models import IdempotencyRecord

HEADER = "Idempotency-Key"
RETENTION = timedelta(hours=24)
MAX_KEY_LENGTH = 120


class IdempotencyKeyReusedError(DomainError):
    status_code = 422
    code = "IDEMPOTENCY_KEY_REUSED"
    title = "Idempotency key was used with a different request"


class InvalidIdempotencyKeyError(DomainError):
    status_code = 400
    code = "INVALID_IDEMPOTENCY_KEY"
    title = "Invalid Idempotency-Key header"


def _fingerprint(request: Request) -> str:
    """Hash the parsed payload; uploaded files contribute name and size, not content."""
    data: Any = request.data
    getlist = getattr(data, "getlist", None)
    payload: dict[str, list[Any]] = {}
    for name in data:
        values = getlist(name) if callable(getlist) else [data[name]]
        payload[str(name)] = [
            f"file:{v.name}:{v.size}" if hasattr(v, "read") else v for v in values
        ]
    canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def idempotent(view: Callable[..., Response]) -> Callable[..., Response]:
    """Decorate a DRF view method (`create`, an `@action`, ...) taking `(self, request, ...)`."""

    @wraps(view)
    def wrapper(self: Any, request: Request, *args: Any, **kwargs: Any) -> Response:
        key = request.headers.get(HEADER)
        if not key:
            return view(self, request, *args, **kwargs)
        if len(key) > MAX_KEY_LENGTH:
            raise InvalidIdempotencyKeyError(f"Key must be at most {MAX_KEY_LENGTH} characters.")

        scope = f"{actor_identity(request)}:{request.method}:{request.path}"
        digest = _fingerprint(request)
        cutoff = timezone.now() - RETENTION
        IdempotencyRecord.objects.filter(scope=scope, key=key, created_at__lt=cutoff).delete()

        record = IdempotencyRecord.objects.filter(scope=scope, key=key).first()
        if record is not None:
            if record.request_hash != digest:
                raise IdempotencyKeyReusedError(
                    "This Idempotency-Key was already used with a different request body."
                )
            replay = Response(record.response_body, status=record.status_code)
            replay["Idempotent-Replayed"] = "true"
            return replay

        response = view(self, request, *args, **kwargs)
        if 200 <= response.status_code < 300:
            # A concurrent retry may have stored the same key first; its result is equivalent.
            with contextlib.suppress(IntegrityError):
                IdempotencyRecord.objects.create(
                    scope=scope,
                    key=key,
                    request_hash=digest,
                    status_code=response.status_code,
                    response_body=json.loads(json.dumps(response.data, default=str)),
                )
        return response

    return wrapper
