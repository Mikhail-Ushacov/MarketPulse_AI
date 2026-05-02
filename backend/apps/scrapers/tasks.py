"""Huey background tasks and periodic cron schedules."""

from __future__ import annotations

from datetime import datetime

from django.utils import timezone
from huey import crontab
from huey.contrib.djhuey import db_periodic_task, db_task

from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.scheduling import is_due
from apps.scrapers.services import execute_discovery_scrape, execute_listing_scrape


@db_task(retries=2, retry_delay=15)
def run_listing_scrape_task(
    listing_id: str,
    run_id: str,
    triggered_by: str = ScrapeRun.TriggeredBy.USER,
) -> str:
    """Execute a queued listing scrape asynchronously inside Huey worker thread."""
    run = execute_listing_scrape(listing_id, run_id=run_id, triggered_by=triggered_by)
    return str(run.status)


@db_task(retries=0)
def propose_selector_fix_task(run_id: str, selector_name: str, selector_value: str) -> str | None:
    """Look for a replacement selector after a scrape reported a layout change."""
    from apps.scrapers.healing import propose_selector_fix

    run = ScrapeRun.objects.select_related("profile", "listing").get(id=run_id)
    proposal = propose_selector_fix(run, selector_name=selector_name, old_selector=selector_value)
    return str(proposal.pk) if proposal else None


@db_task(retries=1, retry_delay=30)
def run_discovery_scrape_task(profile_id: str, run_id: str) -> int:
    """Execute a queued Scrapy catalog discovery run via subprocess."""
    _, discovered = execute_discovery_scrape(profile_id, run_id=run_id)
    return len(discovered)


def enqueue_due_profiles(now: datetime) -> int:
    """Start a run for every enabled profile whose cron expression is due. Returns run count."""
    started = 0
    for profile in ScraperProfile.objects.filter(is_enabled=True, competitor__is_active=True):
        if not is_due(profile, now):
            continue
        # Claim the slot first: a second scheduler loses the compare-and-set and skips it.
        claimed = ScraperProfile.objects.filter(
            pk=profile.pk, last_scheduled_at=profile.last_scheduled_at
        ).update(last_scheduled_at=now)
        if not claimed:
            continue

        if profile.engine == ScraperProfile.Engine.SCRAPY:
            run = ScrapeRun.objects.create(
                profile=profile,
                triggered_by=ScrapeRun.TriggeredBy.SCHEDULE,
                status=ScrapeRun.Status.QUEUED,
            )
            run_discovery_scrape_task(str(profile.id), str(run.id))
            started += 1
            continue

        for listing in profile.listings.filter(is_active=True):
            run = ScrapeRun.objects.create(
                profile=profile,
                listing=listing,
                triggered_by=ScrapeRun.TriggeredBy.SCHEDULE,
                status=ScrapeRun.Status.QUEUED,
            )
            run_listing_scrape_task(str(listing.id), str(run.id), ScrapeRun.TriggeredBy.SCHEDULE)
            started += 1
    return started


@db_periodic_task(crontab(minute="*"))
def dispatch_due_scrapes() -> int:
    """Every minute: run the profiles whose own `schedule_cron` has fired."""
    return enqueue_due_profiles(timezone.now())
