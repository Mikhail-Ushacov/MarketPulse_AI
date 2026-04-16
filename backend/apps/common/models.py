"""Abstract base models enforcing consistent UUID keys and audit timestamps."""

from __future__ import annotations

import uuid

from django.db import models


class TimestampedModel(models.Model):
    """Abstract base adding UTC creation and modification timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class UUIDTimestampedModel(TimestampedModel):
    """Abstract base with UUID4 primary key for public API resource identifiers."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class AuditEvent(UUIDTimestampedModel):
    """Append-only record of a sensitive action (who did what, to which object, from where)."""

    actor_user = models.ForeignKey(
        "accounts.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_events",
    )
    # Denormalised so the trail survives deletion of the user or API key.
    actor_label = models.CharField(max_length=120)
    action = models.CharField(max_length=80, db_index=True)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = (models.Index(fields=("target_type", "target_id"), name="idx_audit_target"),)

    def __str__(self) -> str:
        return f"{self.actor_label}: {self.action}"


class IdempotencyRecord(UUIDTimestampedModel):
    """Stored outcome of a POST sent with `Idempotency-Key`, replayed on retries."""

    scope = models.CharField(max_length=200)
    key = models.CharField(max_length=120)
    request_hash = models.CharField(max_length=64)
    status_code = models.PositiveSmallIntegerField()
    response_body = models.JSONField(null=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=("scope", "key"), name="uq_idempotency_scope_key"),
        )

    def __str__(self) -> str:
        return f"{self.scope} / {self.key}"
