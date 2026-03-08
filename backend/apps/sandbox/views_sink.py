"""Built-in receiver for outbound signed webhooks: verifies and records every attempt."""

from __future__ import annotations

import hmac
import time
import uuid

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.integrations.models import WebhookEndpoint
from apps.integrations.services.webhook_service import sign_webhook_payload
from apps.sandbox.chaos import evaluate, get_config
from apps.sandbox.models import WebhookSinkEvent

# Same tolerance as Stripe: a captured request cannot be replayed after five minutes.
TIMESTAMP_TOLERANCE_SECONDS = 300

# Django title-cases incoming header names, so look them up by their canonical spelling.
SIGNED_HEADERS = (
    "X-MarketPulse-Event",
    "X-MarketPulse-Delivery",
    "X-MarketPulse-Timestamp",
    "X-MarketPulse-Signature",
)


def verify_signature(secret: str, headers: dict[str, str], body: bytes) -> str:
    """Return an empty string when the signature is valid, else the reason it is not."""
    timestamp = headers.get("X-MarketPulse-Timestamp", "")
    provided = headers.get("X-MarketPulse-Signature", "")
    if not timestamp or not provided:
        return "missing signature headers"
    try:
        age = abs(time.time() - int(timestamp))
    except ValueError:
        return "timestamp is not an integer"
    if age > TIMESTAMP_TOLERANCE_SECONDS:
        return "timestamp outside tolerance window"

    expected = sign_webhook_payload(secret, timestamp, body)
    # The header may carry several comma-separated signatures (secret rotation).
    candidates = [part.strip() for part in provided.split(",")]
    if any(hmac.compare_digest(expected, candidate) for candidate in candidates):
        return ""
    return "signature mismatch"


@csrf_exempt
@require_POST
def webhook_sink_view(request: HttpRequest, endpoint_id: uuid.UUID) -> HttpResponse:
    endpoint = WebhookEndpoint.objects.filter(pk=endpoint_id).first()
    if endpoint is None:
        return JsonResponse({"detail": "Unknown endpoint."}, status=404)

    body = request.body
    headers = {name: request.headers[name] for name in SIGNED_HEADERS if name in request.headers}
    error = verify_signature(endpoint.secret_key, headers, body)

    failure = evaluate(get_config("WEBHOOK_SINK"))
    if failure is not None:
        status = failure.status_code
    elif error:
        status = 401
    else:
        status = 200

    WebhookSinkEvent.objects.create(
        endpoint=endpoint,
        event_name=headers.get("X-MarketPulse-Event", ""),
        delivery_id=headers.get("X-MarketPulse-Delivery", ""),
        headers=headers,
        body=body.decode("utf-8", errors="replace"),
        signature_valid=not error,
        signature_error=error,
        response_status=status,
    )
    if failure is not None:
        return failure
    if error:
        return JsonResponse({"detail": error}, status=401)
    return JsonResponse({"received": True})
