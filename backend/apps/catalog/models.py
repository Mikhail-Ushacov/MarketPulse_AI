"""Core e-commerce pricing and competitor monitoring models."""

from __future__ import annotations

from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.common.models import UUIDTimestampedModel


class Competitor(UUIDTimestampedModel):
    """External competitor storefront tracked by one or more scraper profiles."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=80, unique=True)
    base_url = models.URLField(max_length=300)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class Product(UUIDTimestampedModel):
    """Internal catalog SKU monitored against competitor offers."""

    sku = models.CharField(max_length=64, unique=True, db_index=True)
    title = models.CharField(max_length=220)
    category = models.CharField(max_length=80, db_index=True)
    our_price = models.DecimalField(max_digits=12, decimal_places=2)
    cost_price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=8, default="UAH")
    min_margin_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("10.00"),
    )

    class Meta:
        ordering = ("sku",)

    def __str__(self) -> str:
        return f"{self.sku} — {self.title}"


class CompetitorListing(UUIDTimestampedModel):
    """Mapping between an internal Product and a competitor product page."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="listings",
    )
    competitor = models.ForeignKey(
        Competitor,
        on_delete=models.CASCADE,
        related_name="listings",
    )
    scraper_profile = models.ForeignKey(
        "scrapers.ScraperProfile",
        on_delete=models.PROTECT,
        related_name="listings",
    )
    url = models.URLField(max_length=500)
    external_id = models.CharField(max_length=80, blank=True)
    last_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    last_old_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    last_in_stock = models.BooleanField(null=True, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    alert_drop_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("5.00"),
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("-updated_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("product", "competitor", "url"),
                name="uq_listing_product_competitor_url",
            ),
        )

    def __str__(self) -> str:
        return f"{self.product.sku} @ {self.competitor.slug}"


class PriceSnapshot(UUIDTimestampedModel):
    """Immutable historical price/stock/review observation from a scraper run."""

    listing = models.ForeignKey(
        CompetitorListing,
        on_delete=models.CASCADE,
        related_name="snapshots",
    )
    scrape_run = models.ForeignKey(
        "scrapers.ScrapeRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="snapshots",
    )

    class QuarantineState(models.TextChoices):
        NONE = "", "Not quarantined"
        PENDING = "PENDING", "Awaiting review"
        ACCEPTED = "ACCEPTED", "Accepted by operator"
        REJECTED = "REJECTED", "Rejected by operator"

    price = models.DecimalField(max_digits=12, decimal_places=2)
    old_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    in_stock = models.BooleanField(default=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    reviews_count = models.PositiveIntegerField(default=0)
    raw_reviews_sample = models.JSONField(default=list)
    screenshot_path = models.CharField(max_length=500, blank=True)
    quarantine_state = models.CharField(
        max_length=10, choices=QuarantineState.choices, blank=True, default="", db_index=True
    )
    quarantine_reason = models.CharField(max_length=200, blank=True)
    scraped_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("-scraped_at",)
        indexes = (
            models.Index(
                fields=("listing", "-scraped_at"),
                name="idx_snapshot_listing_recent",
            ),
        )

    def __str__(self) -> str:
        return f"{self.listing.product.sku}: {self.price} @ {self.scraped_at:%Y-%m-%d %H:%M}"


class ImportJob(UUIDTimestampedModel):
    """Two-phase bulk product upload: validate into a preview first, write only on commit."""

    class Status(models.TextChoices):
        PREVIEW = "PREVIEW", "Awaiting confirmation"
        COMMITTED = "COMMITTED", "Committed"

    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PREVIEW, db_index=True
    )
    filename = models.CharField(max_length=200)
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.JSONField(default=list)
    errors = models.JSONField(default=list)
    to_create = models.PositiveIntegerField(default=0)
    to_update = models.PositiveIntegerField(default=0)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    committed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.filename} ({self.status})"


class MatchSuggestion(UUIDTimestampedModel):
    """A discovered competitor product that probably corresponds to one of our SKUs."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Awaiting review"
        CONFIRMED = "CONFIRMED", "Confirmed"
        REJECTED = "REJECTED", "Not a match"

    competitor = models.ForeignKey(
        Competitor, on_delete=models.CASCADE, related_name="match_suggestions"
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="match_suggestions")
    scraper_profile = models.ForeignKey(
        "scrapers.ScraperProfile", on_delete=models.CASCADE, related_name="+"
    )
    scraped_title = models.CharField(max_length=300)
    url = models.URLField(max_length=500)
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    confidence = models.FloatField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )

    class Meta:
        ordering = ("-confidence",)
        constraints = (
            models.UniqueConstraint(fields=("competitor", "url"), name="uq_match_competitor_url"),
        )

    def __str__(self) -> str:
        return f"{self.scraped_title} ~ {self.product_id} ({self.confidence:.0f})"


class PriceDailyAggregate(models.Model):
    """One row per listing and day, kept after raw snapshots are pruned."""

    listing = models.ForeignKey(
        CompetitorListing, on_delete=models.CASCADE, related_name="daily_aggregates"
    )
    day = models.DateField()
    min_price = models.DecimalField(max_digits=12, decimal_places=2)
    max_price = models.DecimalField(max_digits=12, decimal_places=2)
    avg_price = models.DecimalField(max_digits=12, decimal_places=2)
    close_price = models.DecimalField(max_digits=12, decimal_places=2)
    samples = models.PositiveIntegerField()

    class Meta:
        ordering = ("-day",)
        constraints = (
            models.UniqueConstraint(fields=("listing", "day"), name="uq_daily_listing_day"),
        )

    def __str__(self) -> str:
        return f"{self.listing_id} {self.day}"


class WatchlistItem(UUIDTimestampedModel):
    """A SKU a user follows closely, with their own undercut threshold."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="watchlist_items"
    )
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="watchers")
    # Flag the item once the cheapest competitor is this many percent below our price.
    threshold_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("5.00"))

    class Meta:
        ordering = ("product__sku",)
        constraints = (
            models.UniqueConstraint(fields=("user", "product"), name="uq_watchlist_user_product"),
        )

    def __str__(self) -> str:
        return f"{self.user_id}:{self.product_id}"
