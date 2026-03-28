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
