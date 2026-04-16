"""Selector playground, SSRF guard, batch scrapes, idempotency and conditional GETs."""

from __future__ import annotations

import socket
from decimal import Decimal
from typing import Any

import httpx
import pytest
import respx
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import ServiceApiKey, User
from apps.catalog.models import Competitor, CompetitorListing
from apps.scrapers.models import ScrapeBatch, ScrapeRun
from apps.scrapers.schemas import ScrapedOffer
from tests.factories import ScriptedScraper, make_listing

pytestmark = pytest.mark.django_db

PAGE = """
<html><body>
  <div class="box"><span class="price">1 299,00 ₴</span><s class="was">1 499,00 ₴</s>
  <b class="stock">Є в наявності</b></div>
</body></html>
"""


@pytest.fixture
def operator_client(api_client: APIClient, operator_user: User) -> APIClient:
    api_client.force_authenticate(user=operator_user)
    return api_client


def _post(client: APIClient, **body: Any) -> Any:
    return client.post(reverse("selector-playground"), body, format="json")


def test_playground_reports_matches_values_and_the_extracted_offer(
    operator_client: APIClient,
) -> None:
    res = _post(
        operator_client,
        html=PAGE,
        selectors={
            "price": ".box .price",
            "stock": ".stock",
            "old_price": ".was",
            "missing": ".nope",
        },
    )
    assert res.status_code == 200
    body = res.json()
    by_name = {row["name"]: row for row in body["results"]}

    assert by_name["price"]["count"] == 1
    assert by_name["price"]["values"] == ["1 299,00 ₴"]
    assert by_name["price"]["parsed_price"] == "1299.00"
    assert by_name["missing"]["count"] == 0
    assert body["offer"]["price"] == "1299.00"
    assert body["offer"]["old_price"] == "1499.00"
    assert body["offer_error"] == ""
    assert set(body["timings_ms"]) == {"fetch", "parse"}


def test_playground_survives_invalid_selectors_and_missing_offer_fields(
    operator_client: APIClient,
) -> None:
    res = _post(operator_client, html=PAGE, selectors={"price": "div[[", "stock": ".stock"})
    assert res.status_code == 200
    body = res.json()
    assert body["results"][0]["error"]
    assert body["offer"] is None
    assert body["offer_error"]

    only_price = _post(operator_client, html=PAGE, selectors={"price": ".price"}).json()
    assert "stock" in only_price["offer_error"]


def test_playground_reads_jsonld(operator_client: APIClient) -> None:
    html = (
        '<script type="application/ld+json">{"@type":"Product","offers":'
        '{"price":"250.00","availability":"https://schema.org/OutOfStock"}}</script>'
    )
    body = _post(operator_client, html=html, price_source="jsonld").json()
    assert body["offer"]["price"] == "250.00"
    assert body["offer"]["in_stock"] is False


def test_playground_input_validation(operator_client: APIClient) -> None:
    neither = _post(operator_client, selectors={"price": ".p"})
    assert neither.status_code == status.HTTP_400_BAD_REQUEST
    both = _post(operator_client, html="x", url="http://127.0.0.1:8000/", selectors={"price": ".p"})
    assert both.status_code == status.HTTP_400_BAD_REQUEST
    empty = _post(operator_client, html="x", selectors={"price": ""})
    assert empty.status_code == status.HTTP_400_BAD_REQUEST


def test_playground_requires_an_operator(api_client: APIClient) -> None:
    assert _post(api_client, html=PAGE, selectors={"price": ".p"}).status_code == 401


def test_playground_blocks_untracked_and_internal_hosts(
    operator_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    metadata = _post(
        operator_client, url="http://169.254.169.254/latest/", selectors={"price": ".p"}
    )
    assert metadata.status_code == 400
    assert metadata.json()["code"] == "URL_NOT_ALLOWED"

    # A tracked competitor whose DNS record points at a private address (DNS rebinding).
    Competitor.objects.create(name="Evil", slug="evil", base_url="http://evil.example")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.5", 80))])
    rebound = _post(operator_client, url="http://evil.example/p", selectors={"price": ".p"})
    assert rebound.status_code == 400
    assert "non-public" in rebound.json()["detail"]

    scheme = _post(operator_client, url="ftp://127.0.0.1/x", selectors={"price": ".p"})
    assert scheme.status_code == 400


@respx.mock
def test_playground_fetches_trusted_sandbox_and_does_not_follow_redirects(
    operator_client: APIClient,
) -> None:
    Competitor.objects.create(name="Demo", slug="demo", base_url="http://127.0.0.1:8000")
    respx.get("http://127.0.0.1:8000/sandbox/shop/page/").mock(
        return_value=httpx.Response(200, text=PAGE)
    )
    ok = _post(
        operator_client,
        url="http://127.0.0.1:8000/sandbox/shop/page/",
        selectors={"price": ".price", "stock": ".stock"},
    ).json()
    assert ok["origin"] == "url"
    assert ok["http_status"] == 200
    assert ok["offer"]["price"] == "1299.00"

    redirect = respx.get("http://127.0.0.1:8000/sandbox/shop/hop/").mock(
        return_value=httpx.Response(302, headers={"Location": "http://10.0.0.1/"})
    )
    hopped = _post(
        operator_client,
        url="http://127.0.0.1:8000/sandbox/shop/hop/",
        selectors={"price": ".price"},
    ).json()
    assert hopped["http_status"] == 302
    assert redirect.call_count == 1


# --- batches ---------------------------------------------------------------------------


def _offer(price: str = "4500.00") -> ScrapedOffer:
    return ScrapedOffer(price=Decimal(price), in_stock=True)


def test_batch_scrapes_selected_listings_and_reports_progress(
    operator_client: APIClient,
    listing: CompetitorListing,
    scraper: ScriptedScraper,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Huey only runs delayed tasks via its scheduler, so run everything inline here.
    monkeypatch.setattr("apps.scrapers.batches.STAGGER_SECONDS", 0)
    second = make_listing(slug="other-shop", sku="SKU-2", category="Audio", url="http://y/p/2")
    scraper.queue = [_offer(), _offer("100.00")]

    res = operator_client.post(
        reverse("scrape-batch-list"),
        {"scope": "LISTINGS", "listing_ids": [str(listing.id), str(second.id)]},
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    body = res.json()
    assert body["total"] == 2
    assert body["finished"] is True
    assert body["progress_pct"] == 100
    assert body["counts"].get("SUCCESS", 0) + body["counts"].get("QUARANTINED", 0) == 2
    assert ScrapeRun.objects.filter(batch_id=body["id"]).count() == 2


def test_batch_scopes_resolve_competitor_category_and_all(
    listing: CompetitorListing,
) -> None:
    from apps.scrapers.batches import resolve_listings

    other = make_listing(slug="other-shop", sku="SKU-2", category="Audio", url="http://y/p/2")
    assert resolve_listings("ALL").count() == 2
    assert list(resolve_listings("COMPETITOR", competitor=other.competitor_id)) == [other]
    assert list(resolve_listings("CATEGORY", category="audio")) == [other]


def test_batch_validation_and_empty_selection(operator_client: APIClient) -> None:
    missing = operator_client.post(
        reverse("scrape-batch-list"), {"scope": "COMPETITOR"}, format="json"
    )
    assert missing.status_code == 400
    assert missing.json()["errors"][0]["field"] == "competitor"

    empty = operator_client.post(reverse("scrape-batch-list"), {"scope": "ALL"}, format="json")
    assert empty.status_code == 422
    assert empty.json()["code"] == "EMPTY_BATCH"


def test_batch_interleaves_competitors() -> None:
    from apps.scrapers.batches import _interleave

    a1 = make_listing(slug="a", sku="A1", url="http://a/1")
    a2 = make_listing(slug="a", sku="A2", url="http://a/2", competitor=a1.competitor)
    b1 = make_listing(slug="b", sku="B1", url="http://b/1")
    assert _interleave([a1, a2, b1]) == [a1, b1, a2]


def test_idempotency_key_replays_instead_of_launching_twice(
    operator_client: APIClient, listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    scraper.queue = [_offer()] * 3
    payload = {"scope": "ALL"}
    first = operator_client.post(
        reverse("scrape-batch-list"), payload, format="json", HTTP_IDEMPOTENCY_KEY="retry-me-1"
    )
    second = operator_client.post(
        reverse("scrape-batch-list"), payload, format="json", HTTP_IDEMPOTENCY_KEY="retry-me-1"
    )
    assert first.status_code == second.status_code == 201
    assert second["Idempotent-Replayed"] == "true"
    assert second.json() == first.json()
    assert ScrapeBatch.objects.count() == 1

    clash = operator_client.post(
        reverse("scrape-batch-list"),
        {"scope": "CATEGORY", "category": "Misc"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="retry-me-1",
    )
    assert clash.status_code == 422
    assert clash.json()["code"] == "IDEMPOTENCY_KEY_REUSED"

    no_key = operator_client.post(reverse("scrape-batch-list"), payload, format="json")
    assert no_key.status_code == 201
    assert ScrapeBatch.objects.count() == 2


def test_batch_detail_supports_conditional_get(
    operator_client: APIClient, listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    scraper.queue = [_offer()]
    batch_id = operator_client.post(
        reverse("scrape-batch-list"), {"scope": "ALL"}, format="json"
    ).json()["id"]
    url = reverse("scrape-batch-detail", kwargs={"pk": batch_id})

    fresh = operator_client.get(url)
    assert fresh.status_code == 200
    etag = fresh["ETag"]

    cached = operator_client.get(url, HTTP_IF_NONE_MATCH=etag)
    assert cached.status_code == 304
    assert not cached.content


def test_api_key_with_scrape_scope_can_launch_batches(
    listing: CompetitorListing, scraper: ScriptedScraper, admin_user: User
) -> None:
    scraper.queue = [_offer()]
    _, token = ServiceApiKey.issue(name="cron", scopes=["scrapes:write"], created_by=admin_user)
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token)
    assert (
        client.post(reverse("scrape-batch-list"), {"scope": "ALL"}, format="json").status_code
        == 201
    )

    _, read_only = ServiceApiKey.issue(name="ro", scopes=["catalog:read"], created_by=admin_user)
    client.credentials(HTTP_X_API_KEY=read_only)
    assert (
        client.post(reverse("scrape-batch-list"), {"scope": "ALL"}, format="json").status_code
        == 403
    )
