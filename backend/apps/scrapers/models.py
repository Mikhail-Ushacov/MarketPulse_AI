"""Scraper configuration (GitOps YAML) and execution run audit models."""

from __future__ import annotations

from django.db import models

from apps.common.models import UUIDTimestampedModel


class ScraperProfile(UUIDTimestampedModel):
    """Persisted scraper rulebook synchronized with `configs/scrapers/*.yaml`."""

    class Engine(models.TextChoices):
        HTTPX_BS4 = "HTTPX_BS4", "HTTPX + BeautifulSoup4"
        PLAYWRIGHT = "PLAYWRIGHT", "Playwright Chromium"
        SCRAPY = "SCRAPY", "Scrapy Spider (Subprocess)"

    slug = models.SlugField(max_length=80, unique=True)
    competitor = models.ForeignKey(
        "catalog.Competitor",
        on_delete=models.CASCADE,
        related_name="scraper_profiles",
    )
    engine = models.CharField(max_length=16, choices=Engine.choices, db_index=True)
    yaml_path = models.CharField(max_length=300, blank=True)
    config_yaml = models.TextField()
    config_hash = models.CharField(max_length=64, db_index=True)
    schedule_cron = models.CharField(max_length=64, default="0 */6 * * *")
    is_enabled = models.BooleanField(default=True, db_index=True)
    last_synced_to_git_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("slug",)

    def __str__(self) -> str:
        return f"{self.slug} [{self.engine}]"


class ScrapeRun(UUIDTimestampedModel):
    """Audit log of an individual scrape execution or bulk discovery spider run."""

    class TriggeredBy(models.TextChoices):
        USER = "USER", "User"
        SCHEDULE = "SCHEDULE", "Schedule"
        BOT = "BOT", "Telegram Bot"

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Running"
        SUCCESS = "SUCCESS", "Success"
        SELECTOR_BROKEN = "SELECTOR_BROKEN", "Selector Broken"
        FAILED = "FAILED", "Failed"

    profile = models.ForeignKey(
        ScraperProfile,
        on_delete=models.CASCADE,
        related_name="runs",
    )
    listing = models.ForeignKey(
        "catalog.CompetitorListing",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scrape_runs",
    )
    triggered_by = models.CharField(
        max_length=16,
        choices=TriggeredBy.choices,
        default=TriggeredBy.USER,
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.QUEUED,
        db_index=True,
    )
    items_scraped = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    error_type = models.CharField(max_length=80, blank=True)
    error_message = models.TextField(blank=True)
    dom_snippet_path = models.CharField(max_length=500, blank=True)
    screenshot_path = models.CharField(max_length=500, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"ScrapeRun({self.profile.slug}, {self.status})"