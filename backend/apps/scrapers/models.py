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
    last_scheduled_at = models.DateTimeField(null=True, blank=True)

    class CircuitState(models.TextChoices):
        CLOSED = "CLOSED", "Closed"
        OPEN = "OPEN", "Open"
        HALF_OPEN = "HALF_OPEN", "Half-open"

    circuit_state = models.CharField(
        max_length=10, choices=CircuitState.choices, default=CircuitState.CLOSED, db_index=True
    )
    consecutive_failures = models.PositiveIntegerField(default=0)
    circuit_opened_at = models.DateTimeField(null=True, blank=True)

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
        CIRCUIT_OPEN = "CIRCUIT_OPEN", "Skipped (circuit open)"
        QUARANTINED = "QUARANTINED", "Price quarantined"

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
    # 64-bit perceptual hash of the page screenshot (hex) and its distance to the previous run.
    visual_hash = models.CharField(max_length=16, blank=True)
    visual_distance = models.PositiveSmallIntegerField(null=True, blank=True)
    batch = models.ForeignKey(
        "scrapers.ScrapeBatch",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="runs",
    )
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"ScrapeRun({self.profile.slug}, {self.status})"


class ScrapeBatch(UUIDTimestampedModel):
    """A set of scrape runs launched together, tracked as one unit of work."""

    class Scope(models.TextChoices):
        LISTINGS = "LISTINGS", "Selected listings"
        COMPETITOR = "COMPETITOR", "Competitor"
        CATEGORY = "CATEGORY", "Product category"
        ALL = "ALL", "All active listings"

    scope = models.CharField(max_length=12, choices=Scope.choices)
    scope_value = models.CharField(max_length=120, blank=True)
    total = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="scrape_batches",
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name_plural = "scrape batches"

    def __str__(self) -> str:
        return f"Batch({self.scope}, {self.total} runs)"


class SelectorHealingProposal(UUIDTimestampedModel):
    """A proposed replacement for a CSS selector that stopped matching, awaiting review."""

    class Source(models.TextChoices):
        HEURISTIC = "HEURISTIC", "DOM heuristic"
        GEMINI = "GEMINI", "Gemini"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        APPLIED = "APPLIED", "Applied"
        REJECTED = "REJECTED", "Rejected"

    profile = models.ForeignKey(
        ScraperProfile, on_delete=models.CASCADE, related_name="healing_proposals"
    )
    run = models.ForeignKey(
        ScrapeRun, on_delete=models.SET_NULL, null=True, related_name="healing_proposals"
    )
    selector_name = models.CharField(max_length=40)
    old_selector = models.CharField(max_length=300)
    new_selector = models.CharField(max_length=300)
    source = models.CharField(max_length=10, choices=Source.choices)
    confidence = models.FloatField(default=0)
    extracted_value = models.CharField(max_length=80, blank=True)
    validation_note = models.CharField(max_length=300, blank=True)
    yaml_diff = models.TextField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    decided_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    pull_request_url = models.URLField(max_length=300, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.profile_id}:{self.selector_name} {self.old_selector} -> {self.new_selector}"
