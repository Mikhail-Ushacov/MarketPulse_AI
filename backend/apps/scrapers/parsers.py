"""Deterministic HTML & monetary string parsing shared across scraper engines."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from bs4 import BeautifulSoup

from apps.scrapers.exceptions import SelectorNotFoundError
from apps.scrapers.schemas import ScrapedOffer, ScraperYamlConfig

_PRICE_RE = re.compile(r"(\d[\d\s\u00a0.,]*\d|\d)")
_RATING_RE = re.compile(r"(\d(?:[.,]\d+)?)")


def parse_decimal_price(raw_text: str) -> Decimal | None:
    """Normalize localized price text (e.g. '4 290,50 UAH', '$1,299.00') to Decimal."""
    cleaned = raw_text.replace("\u00a0", " ").strip()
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


def extract_offer_from_html(
    html: str,
    *,
    url: str,
    config: ScraperYamlConfig,
    http_status: int | None = 200,
    screenshot_path: str = "",
) -> ScrapedOffer:
    """Extract structured ScrapedOffer from HTML using validated YAML CSS selectors."""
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
            dom_snippet=html[:3000],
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
            dom_snippet=html[:3000],
            screenshot_path=screenshot_path,
        )

    stock_el = soup.select_one(sel.stock)
    if stock_el is None:
        raise SelectorNotFoundError(
            f"Stock selector '{sel.stock}' not found on {url}",
            selector_name="stock",
            selector_value=sel.stock,
            url=url,
            http_status=http_status,
            dom_snippet=html[:3000],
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
        in_stock=in_stock,
        rating=rating,
        reviews_count=reviews_count,
        reviews_sample=reviews_sample,
        screenshot_path=screenshot_path,
    )