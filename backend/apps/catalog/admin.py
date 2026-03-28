"""Django admin registrations for catalog models."""

from django.contrib import admin

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product


@admin.register(Competitor)
class CompetitorAdmin(admin.ModelAdmin[Competitor]):
    list_display = ("name", "slug", "base_url", "is_active")
    search_fields = ("name", "slug")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin[Product]):
    list_display = ("sku", "title", "category", "our_price", "cost_price", "currency")
    list_filter = ("category", "currency")
    search_fields = ("sku", "title")


@admin.register(CompetitorListing)
class CompetitorListingAdmin(admin.ModelAdmin[CompetitorListing]):
    list_display = ("product", "competitor", "last_price", "last_in_stock", "last_checked_at")
    list_filter = ("competitor", "is_active", "last_in_stock")


@admin.register(PriceSnapshot)
class PriceSnapshotAdmin(admin.ModelAdmin[PriceSnapshot]):
    list_display = ("listing", "price", "in_stock", "rating", "scraped_at")
    list_filter = ("in_stock",)
