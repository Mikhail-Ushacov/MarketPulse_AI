"""HMAC-SHA256 signed outbound webhooks with exponential backoff retries."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
import uuid
from datetime import timedelta
from typing import Any

import httpx
from django.utils import timezone

from apps.integrations.models import IntegrationDeliveryLog, WebhookEndpoint
from apps.integrations.services.common import log_delivery


def sign_webhook_payload(secret: str, timestamp: str, body_bytes: bytes) -> str:
    """Compute Stripe-style `sha256=<hmac>` signature over `<timestamp>.<body>`."""
    signed_content = f"{timestamp}.".encode() + body_bytes
    digest = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def rotate_endpoint_secret(endpoint: WebhookEndpoint, *, grace_hours: int = 24) -> str:
    """Issue a new secret; the old one keeps signing alongside it until the grace ends."""
    endpoint.previous_secret_key = endpoint.secret_key
    endpoint.previous_secret_expires_at = timezone.now() + timedelta(hours=grace_hours)
    endpoint.secret_key = secrets.token_hex(24)
    endpoint.save(
        update_fields=[
            "secret_key", "previous_secret_key", "previous_secret_expires_at", "updated_at"
        ]
    )  # fmt: skip
    return endpoint.secret_key


def deliver_to_endpoint(
    endpoint: WebhookEndpoint,
    *,
    event_name: str,
    payload: dict[str, Any],
    max_attempts: int = 3,
    base_backoff_seconds: float = 0.5,
) -> IntegrationDeliveryLog:
    """Send signed JSON event with retries and log the final delivery result."""
    delivery_id = str(uuid.uuid4())
    envelope = {
        "id": delivery_id,
        "event": event_name,
        "data": payload,
    }
    body_bytes = json.dumps(envelope, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    timestamp = str(int(time.time()))
    # WHY: During a rotation grace period we sign with both secrets, so a receiver that
    # has only switched one of them keeps verifying. ЧОМУ: під час ротації підписуємо обома
    # секретами, щоб отримувач не втратив верифікацію до оновлення свого ключа.
    signature = ",".join(
        sign_webhook_payload(secret, timestamp, body_bytes) for secret in endpoint.active_secrets()
    )

    headers = {
        "Content-Type": "application/json",
        "X-MarketPulse-Event": event_name,
        "X-MarketPulse-Delivery": delivery_id,
        "X-MarketPulse-Timestamp": timestamp,
        "X-MarketPulse-Signature": signature,
    }

    last_status: int | None = None
    last_excerpt = ""
    attempts_used = 0
    started = time.perf_counter()

    with httpx.Client(timeout=10.0) as client:
        for attempt in range(1, max_attempts + 1):
            attempts_used = attempt
            try:
                resp = client.post(endpoint.target_url, content=body_bytes, headers=headers)
                last_status = resp.status_code
                last_excerpt = resp.text[:1000]
                if 200 <= resp.status_code < 300:
                    latency = int((time.perf_counter() - started) * 1000)
                    return log_delivery(
                        provider=IntegrationDeliveryLog.Provider.WEBHOOK,
                        event_name=event_name,
                        target=endpoint.target_url,
                        status=IntegrationDeliveryLog.Status.DELIVERED,
                        http_status=last_status,
                        attempts=attempts_used,
                        request_payload=envelope,
                        response_excerpt=last_excerpt,
                        latency_ms=latency,
                    )
            except httpx.RequestError as exc:
                last_excerpt = str(exc)

            if attempt < max_attempts and base_backoff_seconds > 0:
                time.sleep(base_backoff_seconds * (2 ** (attempt - 1)))

    latency = int((time.perf_counter() - started) * 1000)
    return log_delivery(
        provider=IntegrationDeliveryLog.Provider.WEBHOOK,
        event_name=event_name,
        target=endpoint.target_url,
        status=IntegrationDeliveryLog.Status.FAILED,
        http_status=last_status,
        attempts=attempts_used,
        request_payload=envelope,
        response_excerpt=last_excerpt,
        latency_ms=latency,
    )


def dispatch_webhook_event(
    event_name: str,
    payload: dict[str, Any],
) -> list[IntegrationDeliveryLog]:
    """Fan out event to all active WebhookEndpoints subscribed to `event_name`."""
    endpoints = WebhookEndpoint.objects.filter(is_active=True)
    logs: list[IntegrationDeliveryLog] = []
    for ep in endpoints:
        events = ep.subscribed_events or []
        if "*" in events or event_name in events:
            logs.append(deliver_to_endpoint(ep, event_name=event_name, payload=payload))
    return logs
