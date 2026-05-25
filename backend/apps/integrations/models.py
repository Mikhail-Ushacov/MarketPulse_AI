"""Models for outbound webhooks, delivery audit logs, and ScraperOps GitHub issues."""

from __future__ import annotations

import secrets
from datetime import datetime

from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import UUIDTimestampedModel


def _generate_webhook_secret() -> str:
    return secrets.token_hex(24)


class WebhookEndpoint(UUIDTimestampedModel):
    """Customer/ERP webhook subscription signed with HMAC-SHA256."""

    name = models.CharField(max_length=120)
    target_url = models.URLField(max_length=500)
    secret_key = models.CharField(max_length=128, default=_generate_webhook_secret)
    # Kept for a grace period after rotation so receivers can switch secrets without downtime.
    previous_secret_key = models.CharField(max_length=128, blank=True)
    previous_secret_expires_at = models.DateTimeField(null=True, blank=True)
    subscribed_events = models.JSONField(default=list)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ("name",)

    def __str__(self) -> str:
        return f"{self.name} -> {self.target_url}"

    def active_secrets(self, now: datetime | None = None) -> list[str]:
        """Current secret first, then the previous one while its grace period lasts."""
        secrets_in_use = [self.secret_key]
        now = now or timezone.now()
        if (
            self.previous_secret_key
            and self.previous_secret_expires_at
            and self.previous_secret_expires_at > now
        ):
            secrets_in_use.append(self.previous_secret_key)
        return secrets_in_use


class IntegrationDeliveryLog(UUIDTimestampedModel):
    """Immutable audit log of every real outbound API delivery attempt."""

    class Provider(models.TextChoices):
        GITHUB_ISSUE = "GITHUB_ISSUE", "GitHub ScraperOps Issue"
        GITHUB_YAML = "GITHUB_YAML", "GitHub GitOps YAML"
        GOOGLE_SHEETS = "GOOGLE_SHEETS", "Google Sheets Export"
        NOTION = "NOTION", "Notion Digest"
        WEBHOOK = "WEBHOOK", "Signed Webhook"
        TELEGRAM = "TELEGRAM", "Telegram Alert"
        DISCORD = "DISCORD", "Discord Embed"
        EMAIL = "EMAIL", "Email Digest"

    class Status(models.TextChoices):
        DELIVERED = "DELIVERED", "Delivered"
        FAILED = "FAILED", "Failed"

    provider = models.CharField(max_length=24, choices=Provider.choices, db_index=True)
    event_name = models.CharField(max_length=80, db_index=True)
    target = models.CharField(max_length=300)
    status = models.CharField(max_length=16, choices=Status.choices, db_index=True)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=1)
    request_payload = models.JSONField(default=dict)
    response_excerpt = models.TextField(blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.provider} [{self.status}] {self.event_name}"


class GitHubIssueRecord(UUIDTimestampedModel):
    """Deduplication index preventing repeated GitHub issues for the same selector drift."""

    class State(models.TextChoices):
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"

    fingerprint = models.CharField(max_length=64, db_index=True)
    scraper_profile = models.ForeignKey(
        "scrapers.ScraperProfile",
        on_delete=models.CASCADE,
        related_name="github_issues",
    )
    issue_number = models.PositiveIntegerField()
    issue_url = models.URLField(max_length=500)
    state = models.CharField(max_length=12, choices=State.choices, default=State.OPEN)

    class Meta:
        ordering = ("-created_at",)
        constraints = (
            models.UniqueConstraint(
                fields=("fingerprint",),
                condition=Q(state="OPEN"),
                name="uq_open_github_issue_fingerprint",
            ),
        )

    def __str__(self) -> str:
        return f"Issue #{self.issue_number} ({self.state})"
