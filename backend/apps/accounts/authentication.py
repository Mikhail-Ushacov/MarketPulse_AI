"""`X-API-Key` authentication for service-to-service integrations."""

from __future__ import annotations

import hmac

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request

from apps.accounts.models import API_KEY_PREFIX, ServiceApiKey, hash_api_key_secret

HEADER = "X-API-Key"


class ApiKeyAuthentication(BaseAuthentication):
    """Authenticate a request as a `ServiceApiKey`.

    `request.user` stays anonymous on purpose: a key never inherits a human role.
    Access is decided by `HasScope` against `request.auth`.
    """

    def authenticate(self, request: Request) -> tuple[AnonymousUser, ServiceApiKey] | None:
        raw = request.headers.get(HEADER)
        if not raw:
            return None

        parts = raw.split("_")
        if len(parts) != 3 or parts[0] != API_KEY_PREFIX:
            raise AuthenticationFailed("Malformed API key.")
        _, prefix, secret = parts

        key = ServiceApiKey.objects.filter(prefix=prefix).first()
        # Hash even for unknown prefixes so the response time does not reveal valid prefixes.
        candidate = hash_api_key_secret(secret)
        expected = key.secret_hash if key else "0" * 64
        if key is None or not hmac.compare_digest(candidate, expected):
            raise AuthenticationFailed("Invalid API key.")
        if not key.is_usable:
            raise AuthenticationFailed("API key is revoked or expired.")

        # last_used_at is a hint, not an audit field: skip the write when it is fresh.
        now = timezone.now()
        if key.last_used_at is None or (now - key.last_used_at).total_seconds() > 60:
            ServiceApiKey.objects.filter(pk=key.pk).update(last_used_at=now)
        return AnonymousUser(), key

    def authenticate_header(self, request: Request) -> str:
        return HEADER
