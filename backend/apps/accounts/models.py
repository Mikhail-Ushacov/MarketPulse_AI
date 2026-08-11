"""User, role definitions, and short-lived Telegram link tokens."""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Iterable
from datetime import datetime, timedelta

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
        VIEWER = "VIEWER", "Viewer (read-only)"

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


class ApiScope(models.TextChoices):
    """Capabilities a service API key can be granted (least privilege)."""

    CATALOG_READ = "catalog:read", "Read catalog and prices"
    CATALOG_WRITE = "catalog:write", "Modify catalog"
    SCRAPES_WRITE = "scrapes:write", "Trigger scrapes"
    INCIDENTS_READ = "incidents:read", "Read CRM incidents"
    EXPORTS_READ = "exports:read", "Download exports"


API_KEY_PREFIX = "mpk"


def hash_api_key_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


class ServiceApiKey(UUIDTimestampedModel):
    """Machine credential sent as `X-API-Key: mpk_<prefix>_<secret>`.

    Only a SHA-256 digest of the secret is stored; the plaintext is shown once at creation.
    """

    name = models.CharField(max_length=120)
    prefix = models.CharField(max_length=12, unique=True, editable=False)
    secret_hash = models.CharField(max_length=64, editable=False)
    scopes = models.JSONField(default=list)
    rate_limit_rpm = models.PositiveIntegerField(default=120)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="api_keys",
    )

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.name} ({API_KEY_PREFIX}_{self.prefix}_…)"

    @classmethod
    def issue(
        cls,
        *,
        name: str,
        scopes: list[str],
        created_by: User | None,
        expires_at: datetime | None = None,
        rate_limit_rpm: int = 120,
    ) -> tuple[ServiceApiKey, str]:
        """Create a key and return it together with the one-time plaintext token."""
        prefix = secrets.token_hex(4)
        secret = secrets.token_hex(24)
        key = cls.objects.create(
            name=name,
            prefix=prefix,
            secret_hash=hash_api_key_secret(secret),
            scopes=scopes,
            created_by=created_by,
            expires_at=expires_at,
            rate_limit_rpm=rate_limit_rpm,
        )
        return key, f"{API_KEY_PREFIX}_{prefix}_{secret}"

    @property
    def is_usable(self) -> bool:
        if self.revoked_at is not None:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()

    def has_scopes(self, required: Iterable[str]) -> bool:
        return set(required).issubset(self.scopes)


class NotificationPreference(UUIDTimestampedModel):
    """Which alerts a user wants on a channel: nothing below `min_severity` is sent."""

    class Channel(models.TextChoices):
        TELEGRAM = "TELEGRAM", "Telegram"
        EMAIL = "EMAIL", "Email digest"

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notification_prefs")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    min_severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.LOW)
    enabled = models.BooleanField(default=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("user", "channel"), name="uq_notification_user_channel"
            ),
        )

    def __str__(self) -> str:
        return f"{self.user_id}:{self.channel}>={self.min_severity}"


SEVERITY_ORDER = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


def severity_at_least(severity: str, minimum: str) -> bool:
    return SEVERITY_ORDER.index(severity) >= SEVERITY_ORDER.index(minimum)


RECOVERY_CODE_COUNT = 8


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(code.strip().lower().encode("utf-8")).hexdigest()


class TotpDevice(UUIDTimestampedModel):
    """Authenticator-app second factor. Inactive until the first code is confirmed."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="totp_device")
    secret = models.CharField(max_length=64)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # SHA-256 digests of unused recovery codes; a code is removed when spent.
    recovery_hashes = models.JSONField(default=list)
    # Last accepted time-step, so one code cannot be replayed within its window.
    last_used_step = models.BigIntegerField(default=0)

    def __str__(self) -> str:
        return f"TOTP({self.user_id}, confirmed={self.confirmed_at is not None})"

    @property
    def is_active(self) -> bool:
        return self.confirmed_at is not None

    def issue_recovery_codes(self) -> list[str]:
        """Replace stored recovery codes and return the plaintext set (shown once)."""
        codes = [
            f"{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}"
            for _ in range(RECOVERY_CODE_COUNT)
        ]
        self.recovery_hashes = [hash_recovery_code(c) for c in codes]
        self.save(update_fields=["recovery_hashes", "updated_at"])
        return codes
