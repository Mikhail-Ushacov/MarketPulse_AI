"""Deterministic HTML & monetary string parsing shared across scraper engines."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from bs4 import BeautifulSoup

from apps.scrapers.exceptions import SelectorNotFoundError
from apps.scrapers.schemas import ScrapedOffer, ScraperYamlConfig

# Enough of the page to repair a selector from later; the GitHub issue gets a shorter excerpt.
DOM_SNAPSHOT_LIMIT = 150_000

_PRICE_RE = re.compile(r"(\d[\d\s\u00a0.,]*\d|\d)")
_RATING_RE = re.compile(r"(\d(?:[.,]\d+)?)")


def parse_decimal_price(raw_text: str) -> Decimal | None:
    """Normalize localized price text (e.g. '4 290,50 UAH', '$1,299.00') to Decimal."""
    # NBSP and narrow NBSP are how storefronts group thousands in `1 299,00 ₴`.
    cleaned = raw_text.replace("\u00a0", " ").replace("\u202f", " ").strip()
    match = _PRICE_RE.search(cleaned)
    if not match:
        return None

    token = match.group(1).replace(" ", "")
    if "," in token and "." in token:
        # Assume comma is thousands separator when dot follows (e.g. 1,299.00)
        if token.rfind(".") > token.rfind(","):
            token = token.replace(",", "")
        else:
            token = token.replace(".", "").replace(",", ".")
    elif "," in token:
        tail = token.split(",")[-1]
        token = token.replace(",", ".") if len(tail) <= 2 else token.replace(",", "")

    try:
        value = Decimal(token).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    return value if value > 0 else None


def parse_rating(raw_text: str) -> Decimal | None:
    """Extract numeric rating (0..5) from strings like 'Rating: 4.80'."""
    match = _RATING_RE.search(raw_text)
    if not match:
        return None
    try:
        val = Decimal(match.group(1).replace(",", ".")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    return val if Decimal("0") <= val <= Decimal("5") else None


_JSONLD_SELECTOR = 'script[type="application/ld+json"]'
_OUT_OF_STOCK_STATES = {"outofstock", "soldout", "discontinued"}


def _flatten_jsonld(data: Any) -> list[dict[str, Any]]:
    """Return every dict node of a JSON-LD payload, unfolding lists and `@graph`."""
    nodes: list[dict[str, Any]] = []
    if isinstance(data, list):
        for item in data:
            nodes.extend(_flatten_jsonld(item))
    elif isinstance(data, dict):
        nodes.append(data)
        if "@graph" in data:
            nodes.extend(_flatten_jsonld(data["@graph"]))
    return nodes


def _is_type(node: dict[str, Any], expected: str) -> bool:
    declared = node.get("@type")
    return expected in declared if isinstance(declared, list) else declared == expected


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def extract_offer_from_jsonld(
    html: str,
    *,
    url: str,
    http_status: int | None = 200,
    screenshot_path: str = "",
) -> ScrapedOffer:
    """Read price, stock, rating and reviews from a schema.org `Product` JSON-LD block."""
    soup = BeautifulSoup(html, "lxml")

    def broken(name: str, message: str) -> SelectorNotFoundError:
        return SelectorNotFoundError(
            f"{message} on {url}",
            selector_name=name,
            selector_value=_JSONLD_SELECTOR,
            url=url,
            http_status=http_status,
            dom_snippet=html[:DOM_SNAPSHOT_LIMIT],
            screenshot_path=screenshot_path,
        )

    product: dict[str, Any] | None = None
    for script in soup.select(_JSONLD_SELECTOR):
        try:
            payload = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        product = next((n for n in _flatten_jsonld(payload) if _is_type(n, "Product")), None)
        if product is not None:
            break
    if product is None:
        raise broken("jsonld", "No JSON-LD Product block found")

    offers = [o for o in _as_list(product.get("offers")) if isinstance(o, dict)]
    if not offers:
        raise broken("offers", "JSON-LD Product has no offers")
    offer = offers[0]

    price = parse_decimal_price(str(offer.get("price", offer.get("lowPrice", ""))))
    if price is None:
        raise broken("offers.price", "JSON-LD offer has no usable price")

    availability = str(offer.get("availability", "InStock")).rsplit("/", 1)[-1].lower()
    in_stock = availability not in _OUT_OF_STOCK_STATES

    old_price: Decimal | None = None
    for spec in _as_list(offer.get("priceSpecification")):
        if isinstance(spec, dict) and str(spec.get("priceType", "")).endswith("ListPrice"):
            old_price = parse_decimal_price(str(spec.get("price", "")))

    rating_block = product.get("aggregateRating")
    rating = (
        parse_rating(str(rating_block.get("ratingValue", "")))
        if isinstance(rating_block, dict)
        else None
    )

    reviews_sample: list[dict[str, Any]] = []
    for review in _as_list(product.get("review"))[:10]:
        if not isinstance(review, dict):
            continue
        author = review.get("author")
        author_name = author.get("name", "") if isinstance(author, dict) else str(author or "")
        score = review.get("reviewRating")
        score_value = score.get("ratingValue", "") if isinstance(score, dict) else ""
        reviews_sample.append(
            {
                "author": author_name,
                "score": f"{score_value}/5" if score_value != "" else "",
                "text": str(review.get("reviewBody", "")),
            }
        )

    reviews_count = len(_as_list(product.get("review")))
    if isinstance(rating_block, dict) and str(rating_block.get("reviewCount", "")).isdigit():
        reviews_count = int(rating_block["reviewCount"])

    return ScrapedOffer(
        price=price,
        old_price=old_price,
        in_stock=in_stock,
        rating=rating,
        reviews_count=reviews_count,
        reviews_sample=reviews_sample,
        screenshot_path=screenshot_path,
    )


def extract_offer_from_html(
    html: str,
    *,
    url: str,
    config: ScraperYamlConfig,
    http_status: int | None = 200,
    screenshot_path: str = "",
) -> ScrapedOffer:
    """Extract a ScrapedOffer using the profile's `price_source` (CSS selectors or JSON-LD)."""
    if config.price_source == "jsonld":
        return extract_offer_from_jsonld(
            html, url=url, http_status=http_status, screenshot_path=screenshot_path
        )
    assert config.selectors is not None
    sel = config.selectors
    soup = BeautifulSoup(html, "lxml")

    price_el = soup.select_one(sel.price)
    if price_el is None:
        raise SelectorNotFoundError(
            f"Price selector '{sel.price}' not found on {url}",
            selector_name="price",
            selector_value=sel.price,
            url=url,
            http_status=http_status,
            dom_snippet=html[:DOM_SNAPSHOT_LIMIT],
            screenshot_path=screenshot_path,
        )

    parsed_price = parse_decimal_price(price_el.get_text(" ", strip=True))
    if parsed_price is None:
        raise SelectorNotFoundError(
            f"Price selector '{sel.price}' matched non-numeric text: {price_el.get_text()!r}",
            selector_name="price",
            selector_value=sel.price,
            url=url,
            http_status=http_status,
            dom_snippet=html[:DOM_SNAPSHOT_LIMIT],
            screenshot_path=screenshot_path,
        )

    old_price: Decimal | None = None
    if sel.old_price:
        old_el = soup.select_one(sel.old_price)
        if old_el is not None:
            old_price = parse_decimal_price(old_el.get_text(" ", strip=True))

    stock_el = soup.select_one(sel.stock)
    if stock_el is None:
        raise SelectorNotFoundError(
            f"Stock selector '{sel.stock}' not found on {url}",
            selector_name="stock",
            selector_value=sel.stock,
            url=url,
            http_status=http_status,
            dom_snippet=html[:DOM_SNAPSHOT_LIMIT],
            screenshot_path=screenshot_path,
        )

    stock_text = stock_el.get_text(" ", strip=True).lower()
    in_stock = sel.out_of_stock_keyword.lower() not in stock_text

    rating: Decimal | None = None
    if sel.rating:
        rating_el = soup.select_one(sel.rating)
        if rating_el is not None:
            rating = parse_rating(rating_el.get_text(" ", strip=True))

    reviews_sample: list[dict[str, Any]] = []
    if sel.review_item:
        review_nodes = soup.select(sel.review_item)
        for node in review_nodes[:10]:
            author_el = node.select_one(sel.review_author) if sel.review_author else None
            score_el = node.select_one(sel.review_score) if sel.review_score else None
            text_el = node.select_one(sel.review_text) if sel.review_text else None
            reviews_sample.append(
                {
                    "author": author_el.get_text(" ", strip=True) if author_el else "",
                    "score": score_el.get_text(" ", strip=True) if score_el else "",
                    "text": text_el.get_text(" ", strip=True) if text_el else "",
                }
            )
        reviews_count = len(review_nodes)
    else:
        reviews_count = 0

    return ScrapedOffer(
        price=parsed_price,
        old_price=old_price,
        in_stock=in_stock,
        rating=rating,
        reviews_count=reviews_count,
        reviews_sample=reviews_sample,
        screenshot_path=screenshot_path,
    )
