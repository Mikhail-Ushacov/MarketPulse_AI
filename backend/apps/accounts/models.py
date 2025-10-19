"""User, role definitions, and short-lived Telegram link tokens."""

from __future__ import annotations

import secrets
from datetime import timedelta

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from apps.common.models import UUIDTimestampedModel

# Unambiguous uppercase alphabet excluding O/0 and I/1 for manual chat entry
_LINK_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class User(AbstractUser):
    """Custom system user supporting RBAC roles and Telegram chat binding."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin"
        OPERATOR = "OPERATOR", "Operator"

    role = models.CharField(
        max_length=16,
        choices=Role.choices,
        default=Role.OPERATOR,
        db_index=True,
    )
    telegram_chat_id = models.BigIntegerField(null=True, blank=True, unique=True)
    telegram_username = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ("username",)

    def __str__(self) -> str:
        return f"{self.username} ({self.role})"


class TelegramLinkToken(UUIDTimestampedModel):
    """One-time short-lived verification code to bind a Telegram chat to a CRM user."""

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="telegram_link_tokens",
    )
    code = models.CharField(max_length=12, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)

    @classmethod
    def generate_for_user(cls, user: User, ttl_minutes: int = 10) -> TelegramLinkToken:
        """Invalidate prior unused codes for the user and issue a fresh token."""
        now = timezone.now()
        cls.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
        code = "".join(secrets.choice(_LINK_CODE_ALPHABET) for _ in range(8))
        return cls.objects.create(
            user=user,
            code=code,
            expires_at=now + timedelta(minutes=ttl_minutes),
        )

    def is_valid(self) -> bool:
        """Return True if token has not been redeemed and has not expired."""
        return self.used_at is None and self.expires_at > timezone.now()

    def __str__(self) -> str:
        return f"LinkToken({self.user.username}, code={self.code})"