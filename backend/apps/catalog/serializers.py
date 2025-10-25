"""DRF serializers for internal catalog, competitor listings, and price history."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product


class CompetitorSerializer(serializers.ModelSerializer[Competitor]):
    class Meta:
        model = Competitor
        fields = ("id", "name", "slug", "base_url", "is_active", "created_at")
        read_only_fields = ("id", "created_at")


class CompetitorListingSummarySerializer(serializers.ModelSerializer[CompetitorListing]):
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)
    competitor_slug = serializers.CharField(source="competitor.slug", read_only=True)
    scraper_engine = serializers.CharField(source="scraper_profile.engine", read_only=True)
    scraper_slug = serializers.CharField(source="scraper_profile.slug", read_only=True)
    price_diff_pct = serializers.SerializerMethodField()

    class Meta:
        model = CompetitorListing
        fields = (
            "id",
            "competitor",
            "competitor_name",
            "competitor_slug",
            "scraper_profile",
            "scraper_slug",
            "scraper_engine",
            "url",
            "last_price",
            "last_in_stock",
            "last_checked_at",
            "alert_drop_pct",
            "price_diff_pct",
            "is_active",
        )
        read_only_fields = ("id", "last_price", "last_in_stock", "last_checked_at")

    def get_price_diff_pct(self, obj: CompetitorListing) -> float | None:
        if obj.last_price is None or obj.product.our_price <= 0:
            return None
        diff = ((obj.last_price - obj.product.our_price) / obj.product.our_price) * Decimal("100")
        return float(round(diff, 2))


class ProductSerializer(serializers.ModelSerializer[Product]):
    listings = CompetitorListingSummarySerializer(many=True, read_only=True)
    margin_pct = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id",
            "sku",
            "title",
            "category",
            "our_price",
            "cost_price",
            "currency",
            "min_margin_pct",
            "margin_pct",
            "listings",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_margin_pct(self, obj: Product) -> float:
        if obj.our_price <= 0:
            return 0.0
        margin = ((obj.our_price - obj.cost_price) / obj.our_price) * Decimal("100")
        return float(round(margin, 2))


class CompetitorListingSerializer(serializers.ModelSerializer[CompetitorListing]):
    product_sku = serializers.CharField(source="product.sku", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    our_price = serializers.DecimalField(
        source="product.our_price",
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)
    scraper_engine = serializers.CharField(source="scraper_profile.engine", read_only=True)

    class Meta:
        model = CompetitorListing
        fields = (
            "id",
            "product",
            "product_sku",
            "product_title",
            "our_price",
            "competitor",
            "competitor_name",
            "scraper_profile",
            "scraper_engine",
            "url",
            "external_id",
            "last_price",
            "last_in_stock",
            "last_checked_at",
            "alert_drop_pct",
            "is_active",
            "created_at",
        )
        read_only_fields = (
            "id",
            "last_price",
            "last_in_stock",
            "last_checked_at",
            "created_at",
        )


class PriceSnapshotSerializer(serializers.ModelSerializer[PriceSnapshot]):
    screenshot_url = serializers.SerializerMethodField()

    class Meta:
        model = PriceSnapshot
        fields = (
            "id",
            "listing",
            "scrape_run",
            "price",
            "in_stock",
            "rating",
            "reviews_count",
            "raw_reviews_sample",
            "screenshot_path",
            "screenshot_url",
            "scraped_at",
        )
        read_only_fields = fields

    def get_screenshot_url(self, obj: PriceSnapshot) -> str | None:
        if not obj.screenshot_path:
            return None
        return f"/media/{obj.screenshot_path.lstrip('/')}"


class EnqueuedScrapeResponseSerializer(serializers.Serializer[dict[str, Any]]):
    run_id = serializers.UUIDField()
    status = serializers.CharField()
    listing_id = serializers.UUIDField()