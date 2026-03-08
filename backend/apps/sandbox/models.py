"""Database-backed storefronts, fault-injection settings and a webhook receiver log."""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from apps.common.models import TimestampedModel, UUIDTimestampedModel


class Shop(models.TextChoices):
    DEMOSHOP = "DEMOSHOP", "DemoShop"
    TECHBAZAAR = "TECHBAZAAR", "TechBazaar"


class SandboxProduct(TimestampedModel):
    """Simulated competitor product listing rendered by one of the built-in shops."""

    class RenderMode(models.TextChoices):
        SSR = "SSR", "Server-Side Rendered"
        SPA = "SPA", "Client-Side JS Rendered"

    shop = models.CharField(max_length=16, choices=Shop.choices, default=Shop.DEMOSHOP)
    slug = models.SlugField(max_length=120, unique=True)
    sku = models.CharField(max_length=40)
    brand = models.CharField(max_length=60, blank=True)
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=80, db_index=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    old_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=8, default="UAH")
    in_stock = models.BooleanField(default=True)
    rating = models.DecimalField(max_digits=3, decimal_places=2, default=4.50)
    reviews_json = models.JSONField(default=list)
    render_mode = models.CharField(
        max_length=8,
        choices=RenderMode.choices,
        default=RenderMode.SSR,
    )
    # WHY: Toggling this flag rewrites CSS selectors in HTML templates so ScraperOps
    # SelectorNotFoundError -> Playwright DOM snapshot -> GitHub Issue can be demoed live.
    # ЧОМУ: прапорець ламає верстку однієї сторінки; для всього магазину є ChaosConfig.
    broken_selector_mode = models.BooleanField(default=False)

    class Meta:
        ordering = ("shop", "sku")
        constraints = (models.UniqueConstraint(fields=("shop", "sku"), name="uq_sandbox_shop_sku"),)

    def __str__(self) -> str:
        return f"{self.sku} - {self.title} ({self.price} {self.currency})"


class ChaosConfig(TimestampedModel):
    """Fault injection applied to one sandbox target before it serves a response.

    For `WEBHOOK_SINK` only latency, `error_rate_5xx` and `max_rpm` apply: raising the
    error rate makes outbound deliveries fail so retry/backoff behaviour can be shown.
    """

    class Target(models.TextChoices):
        DEMOSHOP = "DEMOSHOP", "DemoShop"
        TECHBAZAAR = "TECHBAZAAR", "TechBazaar"
        WEBHOOK_SINK = "WEBHOOK_SINK", "Webhook sink"

    target = models.CharField(max_length=16, choices=Target.choices, unique=True)
    latency_ms = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(10_000)])
    error_rate_5xx = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)], help_text="Percent of requests."
    )
    max_rpm = models.PositiveIntegerField(
        default=0, validators=[MaxValueValidator(10_000)], help_text="0 disables the 429 limit."
    )
    captcha_rate = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(100)], help_text="Percent of requests."
    )
    broken_selectors = models.BooleanField(default=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ("target",)

    def __str__(self) -> str:
        return f"Chaos[{self.target}]"


class WebhookSinkEvent(UUIDTimestampedModel):
    """One delivery attempt received by the built-in signed webhook sink."""

    endpoint = models.ForeignKey(
        "integrations.WebhookEndpoint",
        on_delete=models.SET_NULL,
        null=True,
        related_name="sink_events",
    )
    event_name = models.CharField(max_length=80, blank=True, db_index=True)
    delivery_id = models.CharField(max_length=64, blank=True, db_index=True)
    headers = models.JSONField(default=dict)
    body = models.TextField(blank=True)
    signature_valid = models.BooleanField(default=False)
    signature_error = models.CharField(max_length=160, blank=True)
    response_status = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ("-created_at",)

    def __str__(self) -> str:
        return f"{self.event_name or 'event'} [{self.response_status}]"
