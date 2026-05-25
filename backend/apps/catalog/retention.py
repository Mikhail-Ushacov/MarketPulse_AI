"""Fold old raw snapshots into daily aggregates so history stays cheap to keep."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import PriceDailyAggregate, PriceSnapshot

RAW_RETENTION_DAYS = 90


@transaction.atomic
def rollup_old_snapshots(*, older_than_days: int = RAW_RETENTION_DAYS) -> tuple[int, int]:
    """Aggregate then delete raw snapshots older than the cut-off. Returns (days, deleted)."""
    cutoff = timezone.now() - timedelta(days=older_than_days)
    old = list(
        PriceSnapshot.objects.filter(scraped_at__lt=cutoff)
        .exclude(quarantine_state__in=["PENDING", "REJECTED"])
        .order_by("scraped_at")
        .values("id", "listing_id", "price", "scraped_at")
    )
    groups: dict[tuple[UUID, date], list[Decimal]] = defaultdict(list)
    for row in old:
        groups[(row["listing_id"], row["scraped_at"].date())].append(row["price"])

    for (listing_id, day), values in groups.items():
        # Re-running must be safe, so an existing day is replaced rather than duplicated.
        PriceDailyAggregate.objects.update_or_create(
            listing_id=listing_id,
            day=day,
            defaults={
                "min_price": min(values),
                "max_price": max(values),
                "avg_price": (sum(values, Decimal(0)) / len(values)).quantize(Decimal("0.01")),
                "close_price": values[-1],
                "samples": len(values),
            },
        )
    deleted, _ = PriceSnapshot.objects.filter(
        id__in=[row["id"] for row in old], scraped_at__lt=cutoff
    ).delete()
    # Rejected / pending ones are not part of history; drop them with the rest once expired.
    stale, _ = PriceSnapshot.objects.filter(
        scraped_at__lt=cutoff, quarantine_state__in=["PENDING", "REJECTED"]
    ).delete()
    return len(groups), deleted + stale
