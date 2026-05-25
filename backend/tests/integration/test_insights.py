"""Fuzzy matching, market index, retention, secret rotation and the weekly digest."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx
from django.core import mail
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import NotificationPreference, User
from apps.catalog.market_index import compute_index
from apps.catalog.matching import attributes, best_match, score
from apps.catalog.models import (
    CompetitorListing,
    MatchSuggestion,
    PriceDailyAggregate,
    PriceSnapshot,
    Product,
)
from apps.catalog.retention import rollup_old_snapshots
from apps.integrations.models import WebhookEndpoint
from apps.integrations.services.digest_service import send_weekly_digest
from apps.integrations.services.webhook_service import (
    deliver_to_endpoint,
    rotate_endpoint_secret,
    sign_webhook_payload,
)

pytestmark = pytest.mark.django_db


def test_matching_prefers_same_capacity_over_similar_name() -> None:
    assert attributes("Samsung Galaxy S24 256 ГБ") == {"256гб"}
    near = score("Смартфон Samsung Galaxy S24 128GB", "Samsung Galaxy S24 256GB")
    same = score("Смартфон Samsung Galaxy S24 256GB чорний", "Samsung Galaxy S24 256GB")
    assert same > near and same >= 72 > near


def test_best_match_returns_none_below_threshold(listing: CompetitorListing) -> None:
    listing.product.title = "Keychron K2 Pro"
    listing.product.save()
    products = list(Product.objects.all())
    hit = best_match("Клавіатура Keychron K2 Pro", products)
    assert hit is not None and hit[0].pk == listing.product.pk
    assert best_match("Холодильник Bosch", products) is None


def test_confirming_a_suggestion_creates_the_listing(
    api_client: APIClient, admin_user: User, listing: CompetitorListing
) -> None:
    suggestion = MatchSuggestion.objects.create(
        competitor=listing.competitor, product=listing.product,
        scraper_profile=listing.scraper_profile, scraped_title="x",
        url="http://x/p/new", price=Decimal("4000"), confidence=88,
    )  # fmt: skip
    api_client.force_authenticate(admin_user)
    assert api_client.post(f"/api/v1/catalog/matches/{suggestion.pk}/confirm/").status_code == 200
    assert CompetitorListing.objects.filter(url="http://x/p/new").exists()
    assert api_client.post(f"/api/v1/catalog/matches/{suggestion.pk}/reject/").status_code == 409


def test_market_index_uses_median_of_in_stock_competitors(listing: CompetitorListing) -> None:
    listing.product.our_price = Decimal("4500")
    listing.product.save()
    data = compute_index()
    assert data["overall"] == 100.0 and data["products"][0]["competitors"] == 1
    listing.last_in_stock = False
    listing.save()
    assert compute_index()["overall"] is None


def test_rollup_aggregates_old_snapshots_and_keeps_recent_ones(listing: CompetitorListing) -> None:
    old_day = timezone.now() - timedelta(days=120)
    for price in ("100", "140"):
        PriceSnapshot.objects.create(listing=listing, price=Decimal(price), scraped_at=old_day)
    PriceSnapshot.objects.create(listing=listing, price=Decimal("90"))

    days, deleted = rollup_old_snapshots()
    assert (days, deleted) == (1, 2)
    row = PriceDailyAggregate.objects.get()
    assert (row.min_price, row.max_price, row.avg_price, row.close_price) == (
        Decimal("100"), Decimal("140"), Decimal("120.00"), Decimal("140"),
    )  # fmt: skip
    assert PriceSnapshot.objects.count() == 1
    assert rollup_old_snapshots() == (0, 0)  # idempotent


@respx.mock
def test_rotation_signs_with_both_secrets_until_grace_expires() -> None:
    endpoint = WebhookEndpoint.objects.create(
        name="erp", target_url="http://erp.test/hook", subscribed_events=["*"]
    )
    old = endpoint.secret_key
    new = rotate_endpoint_secret(endpoint, grace_hours=1)
    assert new != old and endpoint.active_secrets() == [new, old]

    route = respx.post("http://erp.test/hook").mock(return_value=httpx.Response(200))
    deliver_to_endpoint(endpoint, event_name="x", payload={}, max_attempts=1)
    request = route.calls.last.request
    stamp = request.headers["X-MarketPulse-Timestamp"]
    expected = ",".join(sign_webhook_payload(s, stamp, request.content) for s in (new, old))
    assert request.headers["X-MarketPulse-Signature"] == expected

    endpoint.previous_secret_expires_at = timezone.now() - timedelta(seconds=1)
    assert endpoint.active_secrets() == [new]


def test_rotate_secret_endpoint_returns_secret_once(
    api_client: APIClient, admin_user: User
) -> None:
    endpoint = WebhookEndpoint.objects.create(name="a", target_url="http://a.test/h")
    api_client.force_authenticate(admin_user)
    res = api_client.post(
        f"/api/v1/integrations/webhooks/{endpoint.pk}/rotate-secret/", {"grace_hours": 2}
    )
    assert res.status_code == 200 and len(res.data["secret_key"]) == 48
    assert "secret_key" not in api_client.get(f"/api/v1/integrations/webhooks/{endpoint.pk}/").data


def test_digest_goes_only_to_opted_in_users(
    admin_user: User, operator_user: User, listing: CompetitorListing, settings: Any
) -> None:
    NotificationPreference.objects.create(user=admin_user, channel="EMAIL")
    assert send_weekly_digest() == 1
    assert [m.to for m in mail.outbox] == [[admin_user.email]]
    sent = mail.outbox[0]
    assert isinstance(sent, EmailMultiAlternatives)
    assert "Market price index" in str(sent.alternatives[0][0])
