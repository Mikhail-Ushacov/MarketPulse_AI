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