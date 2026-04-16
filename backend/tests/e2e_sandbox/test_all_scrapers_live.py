"""Real end-to-end tests running HTTPX+BS4, Playwright, and Scrapy against live_server."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product
from apps.sandbox.models import SandboxProduct
from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.services import execute_discovery_scrape, execute_listing_scrape


def _create_sandbox_fixture_pair(
    *,
    slug: str,
    sku: str,
    price: Decimal,
    render_mode: str,
) -> tuple[SandboxProduct, Product]:
    sb = SandboxProduct.objects.create(
        slug=slug,
        sku=sku,
        title=f"Product {sku}",
        category="Peripherals",
        price=price,
        in_stock=True,
        rating=Decimal("4.75"),
        render_mode=render_mode,
        reviews_json=[{"author": "BotCheck", "rating": 5, "text": "Works great"}],
    )
    prod = Product.objects.create(
        sku=sku,
        title=sb.title,
        category=sb.category,
        our_price=price + Decimal("200.00"),
        cost_price=price - Decimal("500.00"),
    )
    return sb, prod


@pytest.mark.django_db(transaction=True)
def test_httpx_bs4_scraper_success_and_broken_selector(
    live_server: Any,
    settings: Any,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.SANDBOX_BASE_URL = live_server.url

    call_command("seed_demo")
    sb, prod = _create_sandbox_fixture_pair(
        slug="e2e-ssr-mouse",
        sku="E2E-SSR-01",
        price=Decimal("2500.00"),
        render_mode=SandboxProduct.RenderMode.SSR,
    )
    ssr_profile = ScraperProfile.objects.get(slug="demoshop-ssr")
    listing = CompetitorListing.objects.create(
        product=prod,
        competitor=ssr_profile.competitor,
        scraper_profile=ssr_profile,
        url=f"{live_server.url}/sandbox/shop/ssr/product/{sb.slug}/",
    )

    run_ok = execute_listing_scrape(str(listing.id))
    assert run_ok.status == ScrapeRun.Status.SUCCESS
    assert run_ok.items_scraped == 1

    listing.refresh_from_db()
    assert listing.last_price == Decimal("2500.00")
    assert PriceSnapshot.objects.filter(listing=listing).count() == 1

    # Simulate DOM layout drift and assert SelectorNotFoundError artifact capture
    call_command("simulate_market_shift", slug=sb.slug, break_selector=True)
    run_broken = execute_listing_scrape(str(listing.id))
    assert run_broken.status == ScrapeRun.Status.SELECTOR_BROKEN
    assert run_broken.error_type == "SelectorNotFoundError"
    assert run_broken.dom_snippet_path.startswith("dom_snippets/")
    assert (tmp_path / run_broken.dom_snippet_path).exists()


@pytest.mark.django_db(transaction=True)
def test_playwright_spa_scraper_hydrates_and_saves_screenshot(
    live_server: Any,
    settings: Any,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    settings.SANDBOX_BASE_URL = live_server.url

    call_command("seed_demo")
    sb, prod = _create_sandbox_fixture_pair(
        slug="e2e-spa-headset",
        sku="E2E-SPA-02",
        price=Decimal("5990.00"),
        render_mode=SandboxProduct.RenderMode.SPA,
    )
    spa_profile = ScraperProfile.objects.get(slug="demoshop-spa")
    listing = CompetitorListing.objects.create(
        product=prod,
        competitor=spa_profile.competitor,
        scraper_profile=spa_profile,
        url=f"{live_server.url}/sandbox/shop/spa/product/{sb.slug}/",
    )

    run = execute_listing_scrape(str(listing.id))
    assert run.status == ScrapeRun.Status.SUCCESS
    assert run.screenshot_path.startswith("proofs/")
    assert (tmp_path / run.screenshot_path).exists()

    snap = PriceSnapshot.objects.get(listing=listing)
    assert snap.price == Decimal("5990.00")
    assert snap.reviews_count == 1


@pytest.mark.django_db(transaction=True)
def test_scrapy_subprocess_discovers_paginated_catalog(
    live_server: Any,
    settings: Any,
) -> None:
    settings.SANDBOX_BASE_URL = live_server.url
    call_command("seed_demo")

    # Add an untracked Product matching a Sandbox item to test auto-listing linking
    extra_sku = "E2E-DISC-99"
    SandboxProduct.objects.create(
        slug="e2e-discovered-ssd",
        sku=extra_sku,
        title="Discovered NVMe Drive",
        category="Storage",
        price=Decimal("4100.00"),
        render_mode=SandboxProduct.RenderMode.SSR,
    )
    extra_prod = Product.objects.create(
        sku=extra_sku,
        title="Discovered NVMe Drive",
        category="Storage",
        our_price=Decimal("4300.00"),
        cost_price=Decimal("3200.00"),
    )

    scrapy_profile = ScraperProfile.objects.get(slug="demoshop-catalog-scrapy")
    competitor = Competitor.objects.get(slug="demoshop")
    assert not CompetitorListing.objects.filter(product=extra_prod, competitor=competitor).exists()

    run, discovered = execute_discovery_scrape(
        str(scrapy_profile.id),
        start_urls_override=[f"{live_server.url}/sandbox/shop/catalog/"],
    )
    assert run.status == ScrapeRun.Status.SUCCESS
    assert len(discovered) >= 7  # 6 seeded + 1 created across 3 paginated pages
    assert CompetitorListing.objects.filter(product=extra_prod, competitor=competitor).exists()
