"""Unit tests for monetary normalization, YAML validation, and selector errors."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.scrapers.exceptions import InvalidScraperConfigError, SelectorNotFoundError
from apps.scrapers.parsers import extract_offer_from_html, parse_decimal_price
from apps.scrapers.schemas import ScraperYamlConfig, SelectorMap
from apps.scrapers.services import parse_and_validate_yaml


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("4 290.00 UAH", Decimal("4290.00")),
        ("₴ 3\u00a0890,50", Decimal("3890.50")),
        ("$1,299.99", Decimal("1299.99")),
        ("7490", Decimal("7490.00")),
        ("No price available", None),
    ],
)
def test_parse_decimal_price_variants(raw: str, expected: Decimal | None) -> None:
    assert parse_decimal_price(raw) == expected


def test_yaml_validation_rejects_missing_selectors() -> None:
    bad_yaml = """
slug: broken
competitor_slug: demoshop
engine: HTTPX_BS4
"""
    with pytest.raises(InvalidScraperConfigError):
        parse_and_validate_yaml(bad_yaml)


def test_extract_offer_raises_selector_not_found_with_dom() -> None:
    cfg = ScraperYamlConfig(
        slug="test",
        competitor_slug="demoshop",
        engine="HTTPX_BS4",
        selectors=SelectorMap(price=".product-price", stock=".stock-status"),
    )
    html = "<html><body><span class='price-v2-obfuscated'>100 UAH</span></body></html>"
    with pytest.raises(SelectorNotFoundError) as exc_info:
        extract_offer_from_html(html, url="http://example.local/item", config=cfg)

    assert exc_info.value.selector_name == "price"
    assert "price-v2-obfuscated" in exc_info.value.dom_snippet


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1\u00a0299,00\u00a0₴", Decimal("1299.00")),
        ("23\u202f890,00 ₴", Decimal("23890.00")),
        ("4 290,50 UAH", Decimal("4290.50")),
        ("$1,299.00", Decimal("1299.00")),
        ("Ціна: 7390 грн", Decimal("7390.00")),
        ("безкоштовно", None),
    ],
)
def test_parse_decimal_price_handles_storefront_formats(raw: str, expected: Decimal | None) -> None:
    assert parse_decimal_price(raw) == expected


def test_malformed_css_selector_is_rejected_when_the_profile_is_saved() -> None:
    raw = (
        "slug: bad\ncompetitor_slug: shop\nengine: HTTPX_BS4\n"
        'selectors:\n  price: "div[["\n  stock: ".stock"\n'
    )
    with pytest.raises(InvalidScraperConfigError, match="not a valid CSS selector"):
        parse_and_validate_yaml(raw)
