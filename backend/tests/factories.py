"""Small builders and fakes shared by integration tests."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from apps.catalog.models import Competitor, CompetitorListing, Product
from apps.scrapers.models import ScraperProfile
from apps.scrapers.schemas import ScrapedOffer

PROFILE_YAML = """
slug: fake-profile
competitor_slug: fake-shop
engine: HTTPX_BS4
price_source: jsonld
circuit_breaker:
  failure_threshold: 3
  cooldown_seconds: 60
"""


class ScriptedScraper:
    """Scraper stand-in that returns queued offers, raising any queued exception instead."""

    def __init__(self) -> None:
        self.queue: list[ScrapedOffer | Exception] = []
        self.calls = 0

    def fetch_offer(self, url: str, config: Any, *, media_root: Path | None = None) -> ScrapedOffer:
        self.calls += 1
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_listing(
    *,
    slug: str = "fake-shop",
    sku: str = "SKU-1",
    category: str = "Misc",
    url: str = "http://x/p/1",
    competitor: Competitor | None = None,
) -> CompetitorListing:
    competitor = competitor or Competitor.objects.create(
        name=slug.title(), slug=slug, base_url="http://x"
    )
    profile, _ = ScraperProfile.objects.get_or_create(
        slug=f"{slug}-profile",
        defaults={
            "competitor": competitor,
            "engine": "HTTPX_BS4",
            "config_yaml": PROFILE_YAML.replace("fake-shop", slug),
            "config_hash": "0" * 64,
        },
    )
    product = Product.objects.create(
        sku=sku,
        title=f"Thing {sku}",
        category=category,
        our_price=Decimal("4490.00"),
        cost_price=Decimal("3000.00"),
    )
    return CompetitorListing.objects.create(
        product=product,
        competitor=competitor,
        scraper_profile=profile,
        url=url,
        last_price=Decimal("4500.00"),
        last_in_stock=True,
    )
