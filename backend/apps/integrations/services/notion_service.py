"""Real Notion API digest publisher via official notion-client SDK."""

from __future__ import annotations

import time
from typing import Any, cast

from django.conf import settings
from django.utils import timezone
from notion_client import Client

from apps.crm.models import PriceIncident
from apps.crm.services import OPEN_STATUSES
from apps.integrations.exceptions import (
    IntegrationDeliveryError,
    IntegrationNotConfiguredError,
)
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery


def publish_market_digest_to_notion() -> dict[str, Any]:
    """Create a Notion page summarizing open CRM incidents and AI recommendations."""
    token = str(getattr(settings, "NOTION_TOKEN", "")).strip()
    database_id = str(getattr(settings, "NOTION_DATABASE_ID", "")).strip()
    missing: list[str] = []
    if not token:
        missing.append("NOTION_TOKEN")
    if not database_id:
        missing.append("NOTION_DATABASE_ID")
    if missing:
        raise IntegrationNotConfiguredError("Notion", missing)

    open_incidents = list(
        PriceIncident.objects.filter(status__in=OPEN_STATUSES)
        .select_related("listing__product", "listing__competitor", "ai_recommendation")
        .order_by("-created_at")[:15]
    )

    today_str = timezone.now().strftime("%Y-%m-%d %H:%M UTC")
    page_title = f"MarketPulse Digest — {today_str} ({len(open_incidents)} open)"
    blocks: list[dict[str, Any]] = [
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "Open Market Incidents"}}]
            },
        }
    ]
    for inc in open_incidents:
        ai_part = ""
        ai_rec = getattr(inc, "ai_recommendation", None)
        if ai_rec is not None:
            ai_part = f" | AI: {ai_rec.recommended_action} (price={ai_rec.suggested_price})"
        line = f"[{inc.severity}] {inc.title} — {inc.status}{ai_part}"
        blocks.append(
            {
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": line[:1900]}}]
                },
            }
        )

    started = time.perf_counter()
    try:
        notion = Client(auth=token)
        page = cast(
            dict[str, Any],
            notion.pages.create(
                parent={"database_id": database_id},
                properties={
                    "Name": {"title": [{"text": {"content": page_title}}]},
                },
                children=blocks,
            ),
        )
    except Exception as exc:
        latency = int((time.perf_counter() - started) * 1000)
        log_delivery(
            provider=IntegrationDeliveryLog.Provider.NOTION,
            event_name="export.notion_digest",
            target=database_id,
            status=IntegrationDeliveryLog.Status.FAILED,
            request_payload={"incidents_count": len(open_incidents)},
            response_excerpt=str(exc),
            latency_ms=latency,
        )
        raise IntegrationDeliveryError(f"Notion export failed: {exc}") from exc

    latency = int((time.perf_counter() - started) * 1000)
    page_url = str(page.get("url", ""))
    log_delivery(
        provider=IntegrationDeliveryLog.Provider.NOTION,
        event_name="export.notion_digest",
        target=page_url or database_id,
        status=IntegrationDeliveryLog.Status.DELIVERED,
        http_status=200,
        request_payload={"incidents_included": len(open_incidents)},
        response_excerpt=page_url,
        latency_ms=latency,
    )
    return {
        "page_id": str(page.get("id", "")),
        "page_url": page_url,
        "incidents_included": len(open_incidents),
    }
