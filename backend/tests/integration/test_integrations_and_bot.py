"""Integration tests for GitHub ScraperOps, GitOps YAML, HMAC Webhooks, and Bot API."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import respx
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.integrations.models import (
    GitHubIssueRecord,
    IntegrationDeliveryLog,
    WebhookEndpoint,
)
from apps.integrations.services.github_service import open_or_update_scraper_issue
from apps.integrations.services.webhook_service import (
    deliver_to_endpoint,
    sign_webhook_payload,
)
from apps.scrapers.models import ScraperProfile, ScrapeRun


@respx.mock
def test_github_scraperops_issue_deduplication_and_gitops_push(
    api_client: APIClient,
    admin_user: User,
    settings: Any,
    db: object,
) -> None:
    call_command("seed_demo")
    settings.GITHUB_TOKEN = "ghp_test_token"
    settings.GITHUB_REPO = "owner/marketpulse-demo"

    profile = ScraperProfile.objects.get(slug="demoshop-ssr")
    run = ScrapeRun.objects.create(profile=profile, status=ScrapeRun.Status.SELECTOR_BROKEN)

    issue_route = respx.post("https://api.github.com/repos/owner/marketpulse-demo/issues").mock(
        return_value=httpx.Response(
            201,
            json={"number": 42, "html_url": "https://github.com/owner/marketpulse-demo/issues/42"},
        )
    )
    comment_route = respx.post(
        "https://api.github.com/repos/owner/marketpulse-demo/issues/42/comments"
    ).mock(return_value=httpx.Response(201, json={"id": 999}))

    rec1 = open_or_update_scraper_issue(
        profile=profile,
        run=run,
        selector_name="price",
        selector_value=".product-price",
        dom_snippet="<span class='broken'>100</span>",
    )
    rec2 = open_or_update_scraper_issue(
        profile=profile,
        run=run,
        selector_name="price",
        selector_value=".product-price",
    )

    assert issue_route.call_count == 1
    assert comment_route.call_count == 1
    assert rec1.id == rec2.id
    assert GitHubIssueRecord.objects.count() == 1

    # Test GitOps YAML push endpoint
    contents_url = (
        "https://api.github.com/repos/owner/marketpulse-demo/contents/"
        "configs/scrapers/demoshop-ssr.yaml"
    )
    respx.get(contents_url).mock(return_value=httpx.Response(404))
    respx.put(contents_url).mock(
        return_value=httpx.Response(
            201,
            json={
                "commit": {"sha": "abc123def"},
                "content": {"html_url": "https://github.com/owner/marketpulse-demo/blob/main/x"},
            },
        )
    )

    api_client.force_authenticate(user=admin_user)
    push_res = api_client.post(
        reverse("scraper-profile-push-gitops", kwargs={"pk": str(profile.id)})
    )
    assert push_res.status_code == status.HTTP_200_OK
    assert push_res.data["commit_sha"] == "abc123def"


@respx.mock
def test_signed_webhook_delivery_retries_and_hmac_verification(db: object) -> None:
    ep = WebhookEndpoint.objects.create(
        name="ERP Receiver",
        target_url="https://erp.example.local/hook",
        secret_key="super-secret-key",
        subscribed_events=["price.dropped"],
    )

    route = respx.post("https://erp.example.local/hook").mock(
        side_effect=[
            httpx.Response(502, text="Bad Gateway"),
            httpx.Response(200, text="ok"),
        ]
    )

    log = deliver_to_endpoint(
        ep,
        event_name="price.dropped",
        payload={"sku": "KB-K2PRO-01"},
        max_attempts=3,
        base_backoff_seconds=0.0,
    )
    assert route.call_count == 2
    assert log.status == IntegrationDeliveryLog.Status.DELIVERED
    assert log.attempts == 2

    req = route.calls[0].request
    sig = req.headers["X-MarketPulse-Signature"]
    ts = req.headers["X-MarketPulse-Timestamp"]
    assert sig == sign_webhook_payload("super-secret-key", ts, req.content)


def test_google_sheets_and_notion_fail_honestly_without_credentials(
    api_client: APIClient,
    admin_user: User,
    settings: Any,
    tmp_path: Path,
    db: object,
) -> None:
    call_command("seed_demo")
    settings.GOOGLE_SERVICE_ACCOUNT_JSON_PATH = ""
    settings.GOOGLE_SHEETS_SPREADSHEET_ID = ""
    settings.NOTION_TOKEN = ""
    settings.NOTION_DATABASE_ID = ""

    api_client.force_authenticate(user=admin_user)

    gs_res = api_client.post(reverse("export-google-sheets"))
    assert gs_res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert gs_res.data["code"] == "INTEGRATION_NOT_CONFIGURED"

    notion_res = api_client.post(reverse("export-notion-digest"))
    assert notion_res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert notion_res.data["code"] == "INTEGRATION_NOT_CONFIGURED"

    # Mock Notion SDK when configured
    settings.NOTION_TOKEN = "secret_notion"
    settings.NOTION_DATABASE_ID = "db-123"
    with patch("apps.integrations.services.notion_service.Client") as mock_notion_cls:
        mock_client = MagicMock()
        mock_client.pages.create.return_value = {
            "id": "page-1",
            "url": "https://notion.so/page-1",
        }
        mock_notion_cls.return_value = mock_client
        ok_notion = api_client.post(reverse("export-notion-digest"))
    assert ok_notion.status_code == status.HTTP_200_OK
    assert ok_notion.data["page_id"] == "page-1"


def test_bot_internal_api_linking_and_triage_without_direct_orm(
    api_client: APIClient,
    operator_user: User,
    settings: Any,
    db: object,
) -> None:
    call_command("seed_demo")
    settings.BOT_SERVICE_TOKEN = "test-bot-service-token"

    # Reject unauthenticated call without X-Bot-Service-Token
    unauth = api_client.get(reverse("bot-summary"), {"telegram_chat_id": 777001})
    assert unauth.status_code == status.HTTP_403_FORBIDDEN

    # Operator generates /link code via JWT
    api_client.force_authenticate(user=operator_user)
    link_res = api_client.post(reverse("telegram-link-create"))
    code = link_res.data["code"]
    api_client.force_authenticate(user=None)

    # Bot redeems code using X-Bot-Service-Token
    api_client.credentials(HTTP_X_BOT_SERVICE_TOKEN="test-bot-service-token")
    redeem = api_client.post(
        reverse("bot-link"),
        {"code": code, "telegram_chat_id": 777001, "telegram_username": "op_tg"},
        format="json",
    )
    assert redeem.status_code == status.HTTP_200_OK
    assert redeem.data["username"] == operator_user.username

    summary = api_client.get(reverse("bot-summary"), {"telegram_chat_id": 777001})
    assert summary.status_code == status.HTTP_200_OK
    assert summary.data["open_incidents"] >= 1

    incidents = api_client.get(reverse("bot-incidents"), {"telegram_chat_id": 777001})
    assert incidents.status_code == status.HTTP_200_OK
    first_id = incidents.data[0]["id"]

    tr_res = api_client.patch(
        reverse("bot-incident-transition", kwargs={"pk": first_id}),
        {"telegram_chat_id": 777001, "status": "INVESTIGATING"},
        format="json",
    )
    assert tr_res.status_code == status.HTTP_200_OK
    assert tr_res.data["status"] == "INVESTIGATING"
