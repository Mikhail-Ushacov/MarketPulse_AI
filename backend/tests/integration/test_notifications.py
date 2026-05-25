"""Discord embeds, notification preferences and Telegram price-change approvals."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx
from rest_framework.test import APIClient

from apps.accounts.models import NotificationPreference, User
from apps.catalog.models import CompetitorListing
from apps.crm.models import PriceChangeLog, PriceIncident
from apps.crm.repricing import propose_price_change
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.discord_service import send_incident_discord_alert
from apps.integrations.services.telegram_notifier import (
    _chat_ids_for_severity,
    send_price_change_approval,
)
from bot.handlers.commands import sparkline

pytestmark = pytest.mark.django_db
HOOK = "https://discord.com/api/webhooks/1/abc"


@pytest.fixture
def incident(listing: CompetitorListing) -> PriceIncident:
    return PriceIncident.objects.create(
        listing=listing, incident_type="PRICE_DROP", severity="HIGH", title="Price drop",
        summary="Cheaper by 8%", competitor_price=Decimal("4100"),
    )  # fmt: skip


@respx.mock
def test_discord_retries_after_rate_limit_and_logs_delivery(
    incident: PriceIncident, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.DISCORD_WEBHOOK_URL = HOOK
    monkeypatch.setattr("apps.integrations.services.discord_service.time.sleep", lambda _s: None)
    route = respx.post(HOOK).mock(
        side_effect=[httpx.Response(429, json={"retry_after": 0.2}), httpx.Response(204)]
    )
    log = send_incident_discord_alert(incident)
    assert log is not None and log.status == "DELIVERED" and log.attempts == 2
    embed = json.loads(route.calls.last.request.content)["embeds"][0]
    assert embed["color"] == 0xEA580C and embed["footer"]["text"].endswith("HIGH")


def test_discord_skips_low_severity_and_missing_config(
    incident: PriceIncident, settings: Any
) -> None:
    assert send_incident_discord_alert(incident) is None
    settings.DISCORD_WEBHOOK_URL = HOOK
    settings.DISCORD_MIN_SEVERITY = "CRITICAL"
    assert send_incident_discord_alert(incident) is None
    assert IntegrationDeliveryLog.objects.count() == 0


def test_preferences_filter_telegram_recipients(operator_user: User, admin_user: User) -> None:
    operator_user.telegram_chat_id, admin_user.telegram_chat_id = 1, 2
    operator_user.save()
    admin_user.save()
    NotificationPreference.objects.create(
        user=operator_user, channel="TELEGRAM", min_severity="CRITICAL"
    )
    assert _chat_ids_for_severity("HIGH") == {2}
    assert _chat_ids_for_severity("CRITICAL") == {1, 2}


def test_preferences_api_fills_defaults_and_saves(
    api_client: APIClient, operator_user: User
) -> None:
    api_client.force_authenticate(operator_user)
    assert len(api_client.get("/api/v1/auth/notifications/").data) == 2
    res = api_client.put(
        "/api/v1/auth/notifications/",
        [{"channel": "TELEGRAM", "min_severity": "HIGH", "enabled": False}],
        format="json",
    )
    assert res.status_code == 200
    saved = {p["channel"]: p for p in res.data}
    assert saved["TELEGRAM"]["enabled"] is False and saved["EMAIL"]["min_severity"] == "LOW"


@respx.mock
def test_pending_change_prompts_admins_and_bot_can_approve(
    api_client: APIClient, admin_user: User, operator_user: User, listing: CompetitorListing,
    settings: Any,
) -> None:  # fmt: skip
    settings.TELEGRAM_BOT_TOKEN, settings.BOT_SERVICE_TOKEN = "123:abc", "svc"
    admin_user.telegram_chat_id, operator_user.telegram_chat_id = 10, 11
    admin_user.save()
    operator_user.save()
    product = listing.product
    product.cost_price = Decimal("1000")
    product.save()

    route = respx.post("https://api.telegram.org/bot123:abc/sendMessage").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    change = propose_price_change(
        product, Decimal("4000"), source="MANUAL", actor=operator_user, reason="test"
    )
    send_price_change_approval(change)
    assert route.call_count == 1  # admins only
    body = json.loads(route.calls.last.request.content)
    assert body["chat_id"] == 10
    assert body["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"pc:a:{change.pk.hex}"

    api_client.credentials(HTTP_X_BOT_SERVICE_TOKEN="svc")
    url = f"/api/v1/bot/repricing/{change.pk}/decide/"
    forbidden = api_client.post(url, {"telegram_chat_id": 11, "decision": "approve"}, format="json")
    assert forbidden.status_code == 403
    ok = api_client.post(url, {"telegram_chat_id": 10, "decision": "approve"}, format="json")
    assert ok.status_code == 200 and ok.data["status"] == "APPLIED"
    assert PriceChangeLog.objects.get(pk=change.pk).decided_by == admin_user


def test_bot_price_endpoint_and_sparkline(
    api_client: APIClient, operator_user: User, listing: CompetitorListing, settings: Any
) -> None:
    settings.BOT_SERVICE_TOKEN = "svc"
    operator_user.telegram_chat_id = 5
    operator_user.save()
    api_client.credentials(HTTP_X_BOT_SERVICE_TOKEN="svc")
    res = api_client.get(f"/api/v1/bot/price/{listing.product.sku}/", {"telegram_chat_id": 5})
    assert res.status_code == 200 and res.data["competitors"][0]["price"] == "4500.00"
    assert api_client.get("/api/v1/bot/price/NOPE/", {"telegram_chat_id": 5}).status_code == 404
    assert sparkline([1, 2, 3, 4, 5, 6, 7, 8]) == "▁▂▃▄▅▆▇█"
    assert sparkline([3, 3]) == "▁▁" and sparkline([]) == ""
