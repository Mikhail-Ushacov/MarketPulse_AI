"""Actionable CRM incident tickets and audit notes triggered by market shifts."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.common.models import UUIDTimestampedModel


class PriceIncident(UUIDTimestampedModel):
    """Actionable CRM task generated when a listing violates price, stock, or DOM rules."""

    class IncidentType(models.TextChoices):
        PRICE_DROP = "PRICE_DROP", "Competitor Price Drop"
        OUT_OF_STOCK = "OUT_OF_STOCK", "Competitor Out of Stock"
        NEGATIVE_REVIEWS = "NEGATIVE_REVIEWS", "Negative Reviews Spike"
        SELECTOR_BROKEN = "SELECTOR_BROKEN", "Scraper Selector Broken"
        PROMO_STARTED = "PROMO_STARTED", "Competitor Promotion"
        LAYOUT_DRIFT = "LAYOUT_DRIFT", "Storefront Layout Changed"

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        INVESTIGATING = "INVESTIGATING", "Investigating"
        ACTION_TAKEN = "ACTION_TAKEN", "Action Taken"
        DISMISSED = "DISMISSED", "Dismissed"

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    listing = models.ForeignKey(
        "catalog.CompetitorListing",
        on_delete=models.CASCADE,
        related_name="incidents",
    )
    trigger_snapshot = models.ForeignKey(
        "catalog.PriceSnapshot",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_incidents",
    )
    trigger_run = models.ForeignKey(
        "scrapers.ScrapeRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="triggered_incidents",
    )
    incident_type = models.CharField(
        max_length=24,
        choices=IncidentType.choices,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    severity = models.CharField(
        max_length=16,
        choices=Severity.choices,
        default=Severity.MEDIUM,
        db_index=True,
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_incidents",
    )
    title = models.CharField(max_length=220)
    summary = models.TextField()
    price_delta_pct = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    competitor_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    our_price_at_trigger = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (
            models.Index(fields=("status", "severity"), name="idx_incident_status_sev"),
            models.Index(
                fields=("listing", "incident_type", "status"),
                name="idx_incident_dedup",
            ),
        )

    def __str__(self) -> str:
        return f"[{self.severity}] {self.title} ({self.status})"


class IncidentNote(UUIDTimestampedModel):
    """Audit trail entry (operator comment, status change, assignment, or AI note)."""

    class NoteType(models.TextChoices):
        COMMENT = "COMMENT", "Operator Comment"
        STATUS_CHANGE = "STATUS_CHANGE", "Status Change"
        ASSIGNMENT = "ASSIGNMENT", "Assignment"
        AI_GENERATED = "AI_GENERATED", "AI Analysis"

    incident = models.ForeignKey(
        PriceIncident,
        on_delete=models.CASCADE,
        related_name="notes",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="incident_notes",
    )
    note_type = models.CharField(
        max_length=20,
        choices=NoteType.choices,
        default=NoteType.COMMENT,
    )
    body = models.TextField()

    class Meta:
        ordering = ("created_at",)

    def __str__(self) -> str:
        return f"Note({self.note_type}) on {self.incident_id}"


class PriceChangeLog(UUIDTimestampedModel):
    """One proposed or applied change of our own price, with who asked and who approved."""

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        AI = "AI", "AI recommendation"
        RULE = "RULE", "Repricing rule"
        BOT = "BOT", "Telegram bot"
        IMPORT = "IMPORT", "Bulk import"

    class Status(models.TextChoices):
        PENDING_APPROVAL = "PENDING_APPROVAL", "Pending approval"
        APPLIED = "APPLIED", "Applied"
        REJECTED = "REJECTED", "Rejected"
        ROLLED_BACK = "ROLLED_BACK", "Rolled back"

    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="price_changes"
    )
    incident = models.ForeignKey(
        PriceIncident,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="price_changes",
    )
    rule = models.ForeignKey(
        "crm.RepricingRule",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="changes",
    )
    old_price = models.DecimalField(max_digits=12, decimal_places=2)
    new_price = models.DecimalField(max_digits=12, decimal_places=2)
    source = models.CharField(max_length=8, choices=Source.choices, db_index=True)
    status = models.CharField(
        max_length=18, choices=Status.choices, default=Status.PENDING_APPROVAL, db_index=True
    )
    reason = models.CharField(max_length=300, blank=True)
    margin_override = models.BooleanField(default=False)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (models.Index(fields=("product", "-created_at"), name="idx_pricechange_product"),)

    def __str__(self) -> str:
        return f"{self.product_id}: {self.old_price} -> {self.new_price} ({self.status})"


class RepricingRule(UUIDTimestampedModel):
    """Declarative pricing strategy evaluated against the cheapest competitor listing."""

    class Strategy(models.TextChoices):
        BEAT_LOWEST_PCT = "BEAT_LOWEST_PCT", "Undercut cheapest competitor by %"
        MATCH_LOWEST = "MATCH_LOWEST", "Match cheapest competitor"
        STAY_ABOVE_FLOOR = "STAY_ABOVE_FLOOR", "Hold at margin floor plus %"

    name = models.CharField(max_length=120)
    strategy = models.CharField(max_length=20, choices=Strategy.choices)
    # Percent for BEAT_LOWEST_PCT (undercut) and STAY_ABOVE_FLOOR (premium over the floor).
    value = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    ceiling_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    category = models.CharField(max_length=80, blank=True)
    sku = models.CharField(max_length=64, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name
