"""Django admin registrations for scraper profiles and execution runs."""

from django.contrib import admin

from apps.scrapers.models import ScraperProfile, ScrapeRun


@admin.register(ScraperProfile)
class ScraperProfileAdmin(admin.ModelAdmin[ScraperProfile]):
    list_display = ("slug", "competitor", "engine", "is_enabled", "last_synced_to_git_at")
    list_filter = ("engine", "is_enabled")


@admin.register(ScrapeRun)
class ScrapeRunAdmin(admin.ModelAdmin[ScrapeRun]):
    list_display = (
        "profile",
        "status",
        "triggered_by",
        "items_scraped",
        "duration_ms",
        "created_at",
    )
    list_filter = ("status", "triggered_by")
