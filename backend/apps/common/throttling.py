"""Rate limits: per-scope throttles for human users and a per-key limit for API keys."""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.core.cache import cache
from rest_framework.throttling import BaseThrottle, ScopedRateThrottle, SimpleRateThrottle

if TYPE_CHECKING:
    from rest_framework.request import Request
    from rest_framework.views import APIView


class ApiKeyRateThrottle(SimpleRateThrottle):
    """Limit requests made with `X-API-Key` using the key's own `rate_limit_rpm`."""

    scope = "apikey"
    cache = cache

    def __init__(self) -> None:
        # The rate depends on the key, so it is resolved per request, not at class load.
        pass

    def allow_request(self, request: Request, view: APIView) -> bool:
        # Imported lazily: this module is loaded while DRF settings are still resolving.
        from apps.accounts.models import ServiceApiKey

        key = request.auth
        if not isinstance(key, ServiceApiKey):
            return True
        self.rate = f"{key.rate_limit_rpm}/min"
        limit, window = self.parse_rate(self.rate)
        if limit is None or window is None:
            return True
        self.num_requests, self.duration = limit, window
        self.key = self.cache_format % {"scope": self.scope, "ident": str(key.pk)}
        self.history = self.cache.get(self.key, [])
        self.now = self.timer()
        while self.history and self.history[-1] <= self.now - window:
            self.history.pop()
        if len(self.history) >= limit:
            return self.throttle_failure()
        return self.throttle_success()

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        return None


class ActionThrottleMixin:
    """Apply a named `ScopedRateThrottle` scope to selected viewset actions only."""

    throttle_scope_by_action: dict[str, str] = {}  # noqa: RUF012
    throttle_scope: str | None = None

    def get_throttles(self) -> list[BaseThrottle]:
        throttles = [cls() for cls in getattr(self, "throttle_classes", ())]
        self.throttle_scope = self.throttle_scope_by_action.get(str(getattr(self, "action", "")))
        if self.throttle_scope:
            throttles.append(ScopedRateThrottle())
        return throttles


__all__ = ["ActionThrottleMixin", "ApiKeyRateThrottle", "ScopedRateThrottle"]
