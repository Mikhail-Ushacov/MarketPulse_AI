"""Shared pytest fixtures for MarketPulse AI backend test suite."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing
from apps.sandbox.models import SandboxProduct
from tests.factories import ScriptedScraper, make_listing


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    """Throttle counters and rate-limit windows must not leak between tests."""
    cache.clear()


@pytest.fixture
def admin_user(db: object) -> User:
    user = User.objects.create_user(
        username="test_admin",
        email="admin@example.com",
        password="strong-pass-123",
        role=User.Role.ADMIN,
        is_staff=True,
    )
    return user


@pytest.fixture
def operator_user(db: object) -> User:
    return User.objects.create_user(
        username="test_operator",
        email="operator@example.com",
        password="strong-pass-123",
        role=User.Role.OPERATOR,
    )


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def sample_ssr_product(db: object) -> SandboxProduct:
    return SandboxProduct.objects.create(
        slug="sample-keyboard",
        sku="SKU-SSR-1",
        title="Sample Mechanical Keyboard",
        category="Peripherals",
        price=Decimal("3200.00"),
        in_stock=True,
        render_mode=SandboxProduct.RenderMode.SSR,
        reviews_json=[{"author": "Tester", "rating": 5, "text": "Solid build."}],
    )


@pytest.fixture
def listing(db: object) -> CompetitorListing:
    return make_listing()


@pytest.fixture
def scraper(monkeypatch: pytest.MonkeyPatch) -> ScriptedScraper:
    """Replace the real engines with a scripted fake for the duration of a test."""
    from apps.scrapers import services

    fake = ScriptedScraper()
    monkeypatch.setattr(services, "get_scraper_for_engine", lambda engine: fake)
    return fake
