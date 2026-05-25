"""Post incident embeds to a Discord channel webhook."""

from __future__ import annotations

import time

import httpx
from django.conf import settings

from apps.accounts.models import severity_at_least
from apps.crm.models import PriceIncident
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery

SEVERITY_COLOURS = {
    "LOW": 0x6B7280,
    "MEDIUM": 0xD97706,
    "HIGH": 0xEA580C,
    "CRITICAL": 0xDC2626,
}
MAX_RATE_LIMIT_RETRIES = 2
MAX_RETRY_AFTER_SECONDS = 10.0


def build_incident_embed(incident: PriceIncident) -> dict[str, object]:
    listing = incident.listing
    fields = [
        {"name": "SKU", "value": listing.product.sku, "inline": True},
        {"name": "Competitor", "value": listing.competitor.name, "inline": True},
    ]
    if incident.competitor_price is not None:
        fields.append(
            {
                "name": "Competitor price",
                "value": f"{incident.competitor_price} {listing.product.currency}",
                "inline": True,
            }
        )
    if incident.our_price_at_trigger is not None:
        fields.append(
            {"name": "Our price", "value": str(incident.our_price_at_trigger), "inline": True}
        )
    return {
        "title": incident.title[:256],
        "description": incident.summary[:1000],
        "color": SEVERITY_COLOURS.get(incident.severity, SEVERITY_COLOURS["MEDIUM"]),
        "fields": fields,
        "footer": {"text": f"{incident.incident_type} · {incident.severity}"},
        "timestamp": incident.created_at.isoformat(),
    }


def send_incident_discord_alert(incident: PriceIncident) -> IntegrationDeliveryLog | None:
    """Deliver one embed; honours Discord's 429 `retry_after` before giving up."""
    url = str(getattr(settings, "DISCORD_WEBHOOK_URL", "")).strip()
    if not url:
        return None
    floor = str(getattr(settings, "DISCORD_MIN_SEVERITY", "LOW"))
    if not severity_at_least(incident.severity, floor):
        return None

    body = {"username": "MarketPulse", "embeds": [build_incident_embed(incident)]}
    started = time.perf_counter()
    status_code: int | None = None
    excerpt = ""
    attempts = 0
    with httpx.Client(timeout=10.0) as client:
        for attempt in range(1, MAX_RATE_LIMIT_RETRIES + 2):
            attempts = attempt
            try:
                resp = client.post(url, json=body)
            except httpx.RequestError as exc:
                excerpt = str(exc)
                break
            status_code, excerpt = resp.status_code, resp.text[:500]
            if resp.status_code != 429:
                break
            try:
                wait = float(resp.json().get("retry_after", 1))
            except (ValueError, AttributeError):
                wait = 1.0
            if wait > MAX_RETRY_AFTER_SECONDS:
                break
            time.sleep(wait)

    ok = status_code is not None and 200 <= status_code < 300
    return log_delivery(
        provider=IntegrationDeliveryLog.Provider.DISCORD,
        event_name="discord.incident_alert",
        target="discord:webhook",
        status=IntegrationDeliveryLog.Status.DELIVERED
        if ok
        else IntegrationDeliveryLog.Status.FAILED,
        http_status=status_code,
        attempts=attempts,
        request_payload={"incident_id": str(incident.pk), "embed": body["embeds"]},
        response_excerpt=excerpt,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
