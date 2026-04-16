"""Integration tests for DemoShop SSR, SPA shell, catalog, and market-shift CLI."""

from __future__ import annotations

from decimal import Decimal

from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.sandbox.models import SandboxProduct


def test_sandbox_ssr_and_selector_break_simulation(
    client: Client,
    sample_ssr_product: SandboxProduct,
) -> None:
    url = reverse("sandbox-ssr-product", kwargs={"slug": sample_ssr_product.slug})
    resp = client.get(url)
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert 'class="product-price"' in body
    assert "3200.00 UAH" in body

    call_command(
        "simulate_market_shift",
        slug=sample_ssr_product.slug,
        price_drop_pct=10.0,
        break_selector=True,
    )
    sample_ssr_product.refresh_from_db()
    assert sample_ssr_product.price == Decimal("2880.00")

    resp_broken = client.get(url)
    broken_body = resp_broken.content.decode("utf-8")
    assert 'class="product-price"' not in broken_body
    assert 'class="price-v2-obfuscated"' in broken_body


def test_sandbox_spa_shell_defers_price_to_json_api(
    client: Client,
    sample_ssr_product: SandboxProduct,
) -> None:
    spa_url = reverse("sandbox-spa-product", kwargs={"slug": sample_ssr_product.slug})
    json_url = reverse("sandbox-product-json", kwargs={"slug": sample_ssr_product.slug})

    spa_res = client.get(spa_url)
    assert spa_res.status_code == 200
    assert b"Loading live offer" in spa_res.content
    assert b"3200.00" not in spa_res.content

    api_res = client.get(json_url)
    assert api_res.status_code == 200
    assert api_res.json()["price"] == "3200.00"
