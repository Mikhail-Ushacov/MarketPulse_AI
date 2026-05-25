"""Fuzzy matching of discovered competitor titles to our catalog."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal

from rapidfuzz import fuzz

from apps.catalog.models import Competitor, MatchSuggestion, Product
from apps.scrapers.models import ScraperProfile

MIN_CONFIDENCE = 72.0
_CAPACITY = re.compile(r"\b(\d{1,4})\s?(gb|tb|гб|тб|mah|мач|w|вт)\b", re.IGNORECASE)
_NOISE = re.compile(r"[^\w\s]+", re.UNICODE)


def normalize(title: str) -> str:
    return re.sub(r"\s+", " ", _NOISE.sub(" ", title.lower())).strip()


def attributes(title: str) -> set[str]:
    """Numbers with units: a 256 GB phone is not a match for the 128 GB one."""
    return {f"{n}{unit.lower()}" for n, unit in _CAPACITY.findall(title)}


def score(candidate: str, product_title: str) -> float:
    base = fuzz.token_set_ratio(normalize(candidate), normalize(product_title))
    left, right = attributes(candidate), attributes(product_title)
    if left and right and left != right:
        base -= 30  # conflicting specs outweigh a similar name
    return max(base, 0.0)


def best_match(title: str, products: Iterable[Product]) -> tuple[Product, float] | None:
    ranked = [(p, score(title, p.title)) for p in products]
    if not ranked:
        return None
    product, confidence = max(ranked, key=lambda pair: pair[1])
    return (product, confidence) if confidence >= MIN_CONFIDENCE else None


def suggest_matches(
    competitor: Competitor,
    profile: ScraperProfile,
    items: Iterable[tuple[str, str, Decimal | None]],
) -> list[MatchSuggestion]:
    """Create pending suggestions for (title, url, price) items; existing URLs are skipped."""
    products = list(Product.objects.all())
    created: list[MatchSuggestion] = []
    for title, url, price in items:
        if MatchSuggestion.objects.filter(competitor=competitor, url=url).exists():
            continue
        match = best_match(title, products)
        if match is None:
            continue
        product, confidence = match
        created.append(
            MatchSuggestion.objects.create(
                competitor=competitor, product=product, scraper_profile=profile,
                scraped_title=title[:300], url=url, price=price, confidence=round(confidence, 1),
            )
        )  # fmt: skip
    return created
