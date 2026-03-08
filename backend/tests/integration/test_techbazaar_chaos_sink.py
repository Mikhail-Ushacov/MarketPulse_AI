"""TechBazaar markup, chaos fault injection, and the signed webhook sink."""

from __future__ import annotations

import json
import time
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.integrations.models import WebhookEndpoint
from apps.integrations.services.webhook_service import sign_webhook_payload
from apps.sandbox import chaos
from apps.sandbox.models import ChaosConfig, SandboxProduct, Shop, WebhookSinkEvent
from apps.scrapers.parsers import extract_offer_from_html
from apps.scrapers.services import parse_and_validate_yaml

pytestmark = pytest.mark.django_db


@pytest.fixture
def tb_product() -> SandboxProduct:
    return SandboxProduct.objects.create(
        shop=Shop.TECHBAZAAR,
        slug="tb-test-ssd",
        sku="TB-1",
        brand="Samsung",
        title="SSD Samsung 990 PRO 2TB",
        category="Storage",
        price=Decimal("7390.00"),
        old_price=Decimal("7790.00"),
        rating=Decimal("4.90"),
        reviews_json=[{"author": "Ірина", "rating": 4, "text": "Швидкий диск."}],
    )


JSONLD_CONFIG = "slug: tb-jsonld\ncompetitor_slug: tb\nengine: HTTPX_BS4\nprice_source: jsonld\n"
CSS_CONFIG = """
slug: tb-css
competitor_slug: tb
engine: HTTPX_BS4
selectors:
  price: ".tb-price .tb-price__now"
  old_price: ".tb-price .tb-price__old"
  stock: ".tb-availability"
  out_of_stock_keyword: "немає в наявності"
  rating: ".tb-rating"
"""


def test_techbazaar_page_parses_with_jsonld_and_css(tb_product: SandboxProduct) -> None:
    url = reverse("techbazaar-product", kwargs={"slug": tb_product.slug})
    html = Client().get(url).content.decode()

    for raw in (JSONLD_CONFIG, CSS_CONFIG):
        config, _ = parse_and_validate_yaml(raw)
        offer = extract_offer_from_html(html, url=url, config=config)
        assert offer.price == Decimal("7390.00")
        assert offer.old_price == Decimal("7790.00")
        assert offer.in_stock is True
        assert offer.rating == Decimal("4.90")


def test_techbazaar_out_of_stock_and_layout_drift(tb_product: SandboxProduct) -> None:
    from apps.scrapers.exceptions import SelectorNotFoundError

    tb_product.in_stock = False
    tb_product.save()
    url = reverse("techbazaar-product", kwargs={"slug": tb_product.slug})
    config, _ = parse_and_validate_yaml(JSONLD_CONFIG)
    html = Client().get(url).content.decode()
    assert extract_offer_from_html(html, url=url, config=config).in_stock is False

    chaos.get_config("TECHBAZAAR")
    ChaosConfig.objects.filter(target="TECHBAZAAR").update(broken_selectors=True)
    broken_html = Client().get(url).content.decode()
    with pytest.raises(SelectorNotFoundError):
        extract_offer_from_html(broken_html, url=url, config=config)


def test_techbazaar_catalog_paginates_with_rel_next() -> None:
    for index in range(6):
        SandboxProduct.objects.create(
            shop=Shop.TECHBAZAAR,
            slug=f"tb-item-{index}",
            sku=f"TB-{index}",
            title=f"Item {index}",
            category="Misc",
            price=Decimal("100.00"),
        )
    first = Client().get(reverse("techbazaar-catalog")).content.decode()
    assert first.count('class="tb-card"') == 4
    assert 'rel="next" href="?p=2"' in first
    second = Client().get(reverse("techbazaar-catalog"), {"p": 2}).content.decode()
    assert second.count('class="tb-card"') == 2
    assert 'rel="next"' not in second


def test_demoshop_and_techbazaar_do_not_share_catalogs(
    sample_ssr_product: SandboxProduct, tb_product: SandboxProduct
) -> None:
    demo = Client().get(reverse("sandbox-catalog")).content.decode()
    assert "Sample Mechanical Keyboard" in demo
    assert tb_product.title not in demo
    assert (
        Client().get(reverse("sandbox-ssr-product", kwargs={"slug": tb_product.slug})).status_code
        == 404
    )


def test_techbazaar_rate_limit_returns_429_with_retry_after(tb_product: SandboxProduct) -> None:
    ChaosConfig.objects.update_or_create(target="TECHBAZAAR", defaults={"max_rpm": 3})
    url = reverse("techbazaar-product", kwargs={"slug": tb_product.slug})
    codes = [Client().get(url).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    assert int(Client().get(url)["Retry-After"]) >= 1


def test_chaos_error_and_captcha_use_the_dice(
    monkeypatch: pytest.MonkeyPatch, tb_product: SandboxProduct
) -> None:
    url = reverse("techbazaar-product", kwargs={"slug": tb_product.slug})
    ChaosConfig.objects.update_or_create(
        target="TECHBAZAAR", defaults={"max_rpm": 0, "error_rate_5xx": 50, "captcha_rate": 50}
    )
    monkeypatch.setattr(chaos.rng, "random", lambda: 0.0)
    assert b"captcha-challenge" in Client().get(url).content

    ChaosConfig.objects.filter(target="TECHBAZAAR").update(captcha_rate=0)
    assert Client().get(url).status_code in {500, 502, 503}

    monkeypatch.setattr(chaos.rng, "random", lambda: 0.99)
    assert Client().get(url).status_code == 200


def test_chaos_api_is_admin_only_and_presets_reset_everything(
    api_client: APIClient, admin_user: User, operator_user: User
) -> None:
    api_client.force_authenticate(user=operator_user)
    assert api_client.get(reverse("chaos-list")).status_code == status.HTTP_403_FORBIDDEN

    api_client.force_authenticate(user=admin_user)
    targets = {row["target"] for row in api_client.get(reverse("chaos-list")).json()}
    assert targets == {"DEMOSHOP", "TECHBAZAAR", "WEBHOOK_SINK"}

    res = api_client.patch(
        reverse("chaos-detail", kwargs={"target": "DEMOSHOP"}),
        {"latency_ms": 250},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.json()["latency_ms"] == 250

    api_client.post(reverse("chaos-apply-preset"), {"preset": "flaky_cdn"}, format="json")
    assert ChaosConfig.objects.get(target="DEMOSHOP").latency_ms == 1500
    assert ChaosConfig.objects.get(target="WEBHOOK_SINK").error_rate_5xx == 50

    api_client.post(reverse("chaos-apply-preset"), {"preset": "healthy"}, format="json")
    assert ChaosConfig.objects.get(target="DEMOSHOP").latency_ms == 0
    # TechBazaar keeps its baseline request limit even after a full reset.
    assert ChaosConfig.objects.get(target="TECHBAZAAR").max_rpm == 30

    bad = api_client.post(reverse("chaos-apply-preset"), {"preset": "nope"}, format="json")
    assert bad.status_code == status.HTTP_400_BAD_REQUEST
    assert bad.json()["code"] == "VALIDATION_ERROR"


def _signed_post(
    endpoint: WebhookEndpoint, *, timestamp: int | None = None, secret: str = ""
) -> int:
    body = json.dumps({"id": "d-1", "event": "price.dropped", "data": {"sku": "X"}}).encode()
    ts = str(timestamp if timestamp is not None else int(time.time()))
    signature = sign_webhook_payload(secret or endpoint.secret_key, ts, body)
    response = Client().post(
        reverse("webhook-sink", kwargs={"endpoint_id": endpoint.pk}),
        data=body,
        content_type="application/json",
        HTTP_X_MARKETPULSE_EVENT="price.dropped",
        HTTP_X_MARKETPULSE_DELIVERY="d-1",
        HTTP_X_MARKETPULSE_TIMESTAMP=ts,
        HTTP_X_MARKETPULSE_SIGNATURE=signature,
    )
    return response.status_code


def test_sink_accepts_valid_and_rejects_forged_or_stale_signatures() -> None:
    endpoint = WebhookEndpoint.objects.create(
        name="sink", target_url="http://x/", subscribed_events=["*"]
    )

    assert _signed_post(endpoint) == 200
    assert _signed_post(endpoint, secret="wrong-secret") == 401
    assert _signed_post(endpoint, timestamp=int(time.time()) - 3600) == 401

    events = list(WebhookSinkEvent.objects.order_by("created_at"))
    assert [e.signature_valid for e in events] == [True, False, False]
    assert "tolerance" in events[2].signature_error
    assert events[0].event_name == "price.dropped"


def test_sink_failure_injection_is_recorded_so_retries_are_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    endpoint = WebhookEndpoint.objects.create(
        name="sink", target_url="http://x/", subscribed_events=["*"]
    )
    ChaosConfig.objects.update_or_create(target="WEBHOOK_SINK", defaults={"error_rate_5xx": 100})
    monkeypatch.setattr(chaos.rng, "random", lambda: 0.0)
    monkeypatch.setattr(chaos.rng, "choice", lambda seq: seq[-1])

    assert _signed_post(endpoint) == 503
    event = WebhookSinkEvent.objects.get()
    assert event.response_status == 503
    assert event.signature_valid is True


def test_sink_unknown_endpoint_is_404() -> None:
    url = reverse("webhook-sink", kwargs={"endpoint_id": "00000000-0000-0000-0000-000000000000"})
    assert Client().post(url, data=b"{}", content_type="application/json").status_code == 404


def test_seed_creates_both_shops_and_sink_endpoint() -> None:
    call_command("seed_demo")
    call_command("seed_demo")  # idempotent

    assert SandboxProduct.objects.filter(shop=Shop.TECHBAZAAR).count() == 8
    assert SandboxProduct.objects.filter(shop=Shop.DEMOSHOP).count() == 6
    assert WebhookEndpoint.objects.filter(name="Local webhook sink").count() == 1
    from apps.catalog.models import Competitor, CompetitorListing

    assert set(Competitor.objects.values_list("name", flat=True)) == {"DemoShop", "TechBazaar"}
    listing = CompetitorListing.objects.filter(competitor__slug="techbazaar").first()
    assert listing is not None
    assert listing.snapshots.count() == 31
    assert listing.snapshots.latest("scraped_at").price == listing.last_price


def test_market_tick_is_reproducible_and_shop_specific() -> None:
    call_command("seed_demo")
    before = {p.sku: p.price for p in SandboxProduct.objects.all()}

    call_command("simulate_market_shift", tick="techbazaar", seed=7)
    demo_unchanged = all(
        p.price == before[p.sku] for p in SandboxProduct.objects.filter(shop=Shop.DEMOSHOP)
    )
    assert demo_unchanged
    after_first = {p.sku: p.price for p in SandboxProduct.objects.filter(shop=Shop.TECHBAZAAR)}

    call_command("seed_demo")  # reseeds TechBazaar prices back to baseline
    call_command("simulate_market_shift", tick="techbazaar", seed=7)
    after_second = {p.sku: p.price for p in SandboxProduct.objects.filter(shop=Shop.TECHBAZAAR)}
    assert after_first == after_second
