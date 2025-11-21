"""Huey background tasks and periodic cron schedules."""

from __future__ import annotations

from huey import crontab
from huey.contrib.djhuey import db_periodic_task, db_task

from apps.catalog.models import CompetitorListing
from apps.scrapers.models import ScrapeRun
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


@db_task(retries=1, retry_delay=30)
def run_discovery_scrape_task(profile_id: str, run_id: str) -> int:
    """Execute a queued Scrapy catalog discovery run via subprocess."""
    _, discovered = execute_discovery_scrape(profile_id, run_id=run_id)
    return len(discovered)


@db_periodic_task(crontab(minute="0", hour="*/6"))
def scheduled_active_listings_scrape() -> int:
    """Enqueue periodic scrapes for all enabled single-listing targets every 6h UTC."""
    listings = CompetitorListing.objects.filter(
        is_active=True,
        competitor__is_active=True,
        scraper_profile__is_enabled=True,
    ).select_related("scraper_profile")

    count = 0
    for listing in listings:
        run = ScrapeRun.objects.create(
            profile=listing.scraper_profile,
            listing=listing,
            triggered_by=ScrapeRun.TriggeredBy.SCHEDULE,
            status=ScrapeRun.Status.QUEUED,
        )
        run_listing_scrape_task(str(listing.id), str(run.id), ScrapeRun.TriggeredBy.SCHEDULE)
        count += 1
    return count