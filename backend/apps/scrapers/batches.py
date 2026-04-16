"""Launch many scrapes at once, spread across competitors so no single shop is flooded."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from itertools import zip_longest
from uuid import UUID

from django.db.models import QuerySet

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing
from apps.common.exceptions import DomainError
from apps.scrapers.models import ScrapeBatch, ScrapeRun
from apps.scrapers.tasks import run_listing_scrape_task

MAX_BATCH_SIZE = 500
# Seconds between consecutive task starts. The per-competitor rate limiter still has the
# final say; this just keeps the queue from releasing hundreds of waiting threads at once.
STAGGER_SECONDS = 0.25


class BatchTooLargeError(DomainError):
    status_code = 422
    code = "BATCH_TOO_LARGE"
    title = "Batch is too large"


class EmptyBatchError(DomainError):
    status_code = 422
    code = "EMPTY_BATCH"
    title = "Nothing to scrape"


def resolve_listings(
    scope: str,
    *,
    listing_ids: Sequence[UUID] = (),
    competitor: UUID | None = None,
    category: str = "",
) -> QuerySet[CompetitorListing]:
    queryset = CompetitorListing.objects.filter(
        is_active=True, competitor__is_active=True, scraper_profile__is_enabled=True
    ).select_related("scraper_profile", "competitor")

    if scope == ScrapeBatch.Scope.LISTINGS:
        return queryset.filter(pk__in=listing_ids)
    if scope == ScrapeBatch.Scope.COMPETITOR:
        return queryset.filter(competitor_id=competitor) if competitor else queryset.none()
    if scope == ScrapeBatch.Scope.CATEGORY:
        return queryset.filter(product__category__iexact=category)
    return queryset


def _interleave(listings: Iterable[CompetitorListing]) -> list[CompetitorListing]:
    """Round-robin by competitor: A1, B1, A2, B2 ... instead of A1, A2, B1, B2."""
    by_competitor: dict[UUID, list[CompetitorListing]] = {}
    for listing in listings:
        by_competitor.setdefault(listing.competitor_id, []).append(listing)
    rows = zip_longest(*by_competitor.values())
    return [item for row in rows for item in row if item is not None]


def launch_batch(
    scope: str,
    *,
    created_by: User | None,
    listing_ids: Sequence[UUID] = (),
    competitor: UUID | None = None,
    category: str = "",
) -> ScrapeBatch:
    listings = _interleave(
        resolve_listings(scope, listing_ids=listing_ids, competitor=competitor, category=category)
    )
    if not listings:
        raise EmptyBatchError("No active listings match this selection.")
    if len(listings) > MAX_BATCH_SIZE:
        raise BatchTooLargeError(
            f"{len(listings)} listings selected; the limit is {MAX_BATCH_SIZE} per batch."
        )

    scope_value = str(competitor or category or "")
    batch = ScrapeBatch.objects.create(
        scope=scope, scope_value=scope_value, total=len(listings), created_by=created_by
    )
    runs = ScrapeRun.objects.bulk_create(
        ScrapeRun(
            profile=listing.scraper_profile,
            listing=listing,
            batch=batch,
            triggered_by=ScrapeRun.TriggeredBy.USER,
            status=ScrapeRun.Status.QUEUED,
        )
        for listing in listings
    )
    for position, (listing, run) in enumerate(zip(listings, runs, strict=True)):
        args = (str(listing.id), str(run.id))
        delay = position * STAGGER_SECONDS
        if delay <= 0:
            run_listing_scrape_task(*args)
        else:
            run_listing_scrape_task.schedule(args=args, delay=delay)
    return batch
