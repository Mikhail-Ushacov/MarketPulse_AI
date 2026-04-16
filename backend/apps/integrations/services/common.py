"""Shared delivery logging helper for outbound integrations."""

from __future__ import annotations

from typing import Any

from apps.integrations.models import IntegrationDeliveryLog


def log_delivery(
    *,
    provider: str,
    event_name: str,
    target: str,
    status: str,
    http_status: int | None = None,
    attempts: int = 1,
    request_payload: dict[str, Any] | None = None,
    response_excerpt: str = "",
    latency_ms: int | None = None,
) -> IntegrationDeliveryLog:
    """Persist an IntegrationDeliveryLog entry without raising secondary truncation issues."""
    return IntegrationDeliveryLog.objects.create(
        provider=provider,
        event_name=event_name,
        target=target[:300],
        status=status,
        http_status=http_status,
        attempts=attempts,
        request_payload=request_payload or {},
        response_excerpt=response_excerpt[:2000],
        latency_ms=latency_ms,
    )
