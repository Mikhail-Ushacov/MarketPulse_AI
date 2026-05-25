"""Direct Telegram Bot API push notifier for linked CRM users."""

from __future__ import annotations

import html
import time

import httpx
from django.conf import settings

from apps.accounts.models import NotificationPreference, User, severity_at_least
from apps.crm.models import PriceChangeLog, PriceIncident
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery


def _chat_ids_for_severity(severity: str) -> set[int]:
    """Linked chats whose owner has not muted Telegram or set a higher severity floor."""
    prefs = {
        p.user_id: p
        for p in NotificationPreference.objects.filter(
            channel=NotificationPreference.Channel.TELEGRAM
        )
    }
    chats: set[int] = set()
    for user in User.objects.filter(is_active=True, telegram_chat_id__isnull=False):
        pref = prefs.get(user.pk)
        if pref and (not pref.enabled or not severity_at_least(severity, pref.min_severity)):
            continue
        if user.telegram_chat_id is not None:
            chats.add(user.telegram_chat_id)
    return chats


def send_incident_telegram_alerts(incident: PriceIncident) -> list[IntegrationDeliveryLog]:
    """Send HTML alert message to all Telegram-linked CRM users (plus optional default chat)."""
    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        return []

    chat_ids = _chat_ids_for_severity(incident.severity)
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


def send_price_change_approval(change: PriceChangeLog) -> list[IntegrationDeliveryLog]:
    """Ask every linked admin to approve or reject a pending price change from Telegram."""
    token = str(getattr(settings, "TELEGRAM_BOT_TOKEN", "")).strip()
    if not token:
        return []
    chats = list(
        User.objects.filter(
            is_active=True, role=User.Role.ADMIN, telegram_chat_id__isnull=False
        ).values_list("telegram_chat_id", flat=True)
    )
    if not chats:
        return []

    product = change.product
    text = (
        f"<b>Price change awaiting approval</b>\n"
        f"<code>{html.escape(product.sku)}</code> {html.escape(product.title)}\n"
        f"{change.old_price} → <b>{change.new_price}</b> {html.escape(product.currency)}\n"
        f"Source: {html.escape(change.source)}"
        + (f"\n<i>{html.escape(change.reason)}</i>" if change.reason else "")
    )
    token_id = change.pk.hex  # callback_data is capped at 64 bytes, so no dashes
    keyboard = {
        "inline_keyboard": [
            [
                {"text": "Approve", "callback_data": f"pc:a:{token_id}"},
                {"text": "Reject", "callback_data": f"pc:r:{token_id}"},
            ]
        ]
    }
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    logs: list[IntegrationDeliveryLog] = []
    with httpx.Client(timeout=10.0) as client:
        for chat_id in chats:
            payload = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "reply_markup": keyboard,
            }
            try:
                resp = client.post(url, json=payload)
                ok, code, excerpt = 200 <= resp.status_code < 300, resp.status_code, resp.text[:500]
            except httpx.RequestError as exc:
                ok, code, excerpt = False, None, str(exc)
            logs.append(
                log_delivery(
                    provider=IntegrationDeliveryLog.Provider.TELEGRAM,
                    event_name="telegram.price_change_approval",
                    target=f"chat:{chat_id}",
                    status=(
                        IntegrationDeliveryLog.Status.DELIVERED
                        if ok
                        else IntegrationDeliveryLog.Status.FAILED
                    ),
                    http_status=code,
                    request_payload={"change_id": str(change.pk)},
                    response_excerpt=excerpt,
                )
            )
    return logs
