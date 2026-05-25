"""Huey background tasks for webhooks, Telegram alerts, and GitHub ScraperOps."""

from __future__ import annotations

import logging

from django.conf import settings
from huey import crontab
from huey.contrib.djhuey import db_periodic_task, db_task

from apps.crm.models import PriceChangeLog, PriceIncident
from apps.integrations.services.digest_service import send_weekly_digest
from apps.integrations.services.discord_service import send_incident_discord_alert
from apps.integrations.services.github_service import open_or_update_scraper_issue
from apps.integrations.services.telegram_notifier import (
    send_incident_telegram_alerts,
    send_price_change_approval,
)
from apps.integrations.services.webhook_service import dispatch_webhook_event
from apps.scrapers.models import ScrapeRun

logger = logging.getLogger(__name__)


@db_task(retries=1, retry_delay=15)
def dispatch_incident_notifications_task(incident_id: str) -> None:
    """Fan out newly created CRM incident to webhooks and linked Telegram chats."""
    incident = PriceIncident.objects.select_related(
        "listing__product",
        "listing__competitor",
    ).get(id=incident_id)

    event_map: dict[str, str] = {
        PriceIncident.IncidentType.PRICE_DROP: "price.dropped",
        PriceIncident.IncidentType.OUT_OF_STOCK: "stock.out",
        PriceIncident.IncidentType.NEGATIVE_REVIEWS: "reviews.negative",
        PriceIncident.IncidentType.SELECTOR_BROKEN: "scraper.broken",
        PriceIncident.IncidentType.PROMO_STARTED: "promo.started",
        PriceIncident.IncidentType.LAYOUT_DRIFT: "layout.drifted",
    }
    event_name = event_map.get(incident.incident_type, "incident.created")
    payload = {
        "incident_id": str(incident.id),
        "incident_type": incident.incident_type,
        "severity": incident.severity,
        "sku": incident.listing.product.sku,
        "competitor": incident.listing.competitor.name,
        "title": incident.title,
        "competitor_price": (
            str(incident.competitor_price) if incident.competitor_price is not None else None
        ),
        "our_price": (
            str(incident.our_price_at_trigger)
            if incident.our_price_at_trigger is not None
            else None
        ),
    }
    dispatch_webhook_event(event_name, payload)
    send_incident_telegram_alerts(incident)
    send_incident_discord_alert(incident)


@db_task(retries=1, retry_delay=20)
def dispatch_github_scraperops_task(
    run_id: str,
    selector_name: str,
    selector_value: str,
    dom_snippet: str,
) -> None:
    """Create/comment deduplicated GitHub Issue if GitHub credentials are configured."""
    if not getattr(settings, "GITHUB_TOKEN", "") or not getattr(settings, "GITHUB_REPO", ""):
        logger.info("Skipping GitHub ScraperOps issue: GITHUB_TOKEN/GITHUB_REPO not set.")
        return

    run = ScrapeRun.objects.select_related("profile", "listing").get(id=run_id)
    open_or_update_scraper_issue(
        profile=run.profile,
        run=run,
        selector_name=selector_name,
        selector_value=selector_value,
        dom_snippet=dom_snippet,
    )


@db_task(retries=1, retry_delay=15)
def notify_price_change_pending_task(change_id: str) -> None:
    """Send the approve/reject prompt for a freshly proposed price change."""
    change = PriceChangeLog.objects.select_related("product").get(id=change_id)
    if change.status == PriceChangeLog.Status.PENDING_APPROVAL:
        send_price_change_approval(change)


@db_periodic_task(crontab(day_of_week="1", hour="8", minute="0"))
def weekly_digest_task() -> int:
    """Monday 08:00 server time."""
    return send_weekly_digest()
