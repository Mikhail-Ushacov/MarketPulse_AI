"""Direct Telegram Bot API push notifier for linked CRM users."""

from __future__ import annotations

import html
import time

import httpx
from django.conf import settings

from apps.accounts.models import User
from apps.crm.models import PriceIncident
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery


def send_incident_telegram_alerts(incident: PriceIncident) -> list[IntegrationDeliveryLog]:
    """Send HTML alert message to all Telegram-linked CRM users (plus optional default chat)."""
    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        return []

    chat_ids: set[int] = {
        cid
        for cid in User.objects.filter(
            is_active=True,
            telegram_chat_id__isnull=False,
        ).values_list("telegram_chat_id", flat=True)
        if cid is not None
    }
    default_raw = str(getattr(settings, "TELEGRAM_DEFAULT_CHAT_ID", "")).strip()
    if default_raw.lstrip("-").isdigit():
        chat_ids.add(int(default_raw))

    if not chat_ids:
        return []

    text = (
        f"<b>[{html.escape(incident.severity)}] {html.escape(incident.incident_type)}</b>\n"
        f"{html.escape(incident.title)}\n"
        f"<i>{html.escape(incident.summary)}</i>"
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    logs: list[IntegrationDeliveryLog] = []

    with httpx.Client(timeout=10.0) as client:
        for chat_id in sorted(chat_ids):
            started = time.perf_counter()
            payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
            try:
                resp = client.post(url, json=payload)
                latency = int((time.perf_counter() - started) * 1000)
                ok = 200 <= resp.status_code < 300
                logs.append(
                    log_delivery(
                        provider=IntegrationDeliveryLog.Provider.TELEGRAM,
                        event_name="telegram.incident_alert",
                        target=f"chat:{chat_id}",
                        status=(
                            IntegrationDeliveryLog.Status.DELIVERED
                            if ok
                            else IntegrationDeliveryLog.Status.FAILED
                        ),
                        http_status=resp.status_code,
                        request_payload={"chat_id": chat_id, "incident_id": str(incident.id)},
                        response_excerpt=resp.text[:500],
                        latency_ms=latency,
                    )
                )
            except httpx.RequestError as exc:
                latency = int((time.perf_counter() - started) * 1000)
                logs.append(
                    log_delivery(
                        provider=IntegrationDeliveryLog.Provider.TELEGRAM,
                        event_name="telegram.incident_alert",
                        target=f"chat:{chat_id}",
                        status=IntegrationDeliveryLog.Status.FAILED,
                        request_payload={"chat_id": chat_id, "incident_id": str(incident.id)},
                        response_excerpt=str(exc),
                        latency_ms=latency,
                    )
                )
    return logs
