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
