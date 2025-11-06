"""Database-backed target storefront items for SSR, SPA, and Scrapy targets."""

from __future__ import annotations

from django.db import models

from apps.common.models import TimestampedModel


class SandboxProduct(TimestampedModel):
    """Simulated competitor product listing rendered by the built-in Demo Shop."""

    class RenderMode(models.TextChoices):
        SSR = "SSR", "Server-Side Rendered"
        SPA = "SPA", "Client-Side JS Rendered"

    slug = models.SlugField(max_length=120, unique=True)
    sku = models.CharField(max_length=40, unique=True)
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
    broken_selector_mode = models.BooleanField(default=False)

    class Meta:
        ordering = ("sku",)

    def __str__(self) -> str:
        return f"{self.sku} - {self.title} ({self.price} {self.currency})"