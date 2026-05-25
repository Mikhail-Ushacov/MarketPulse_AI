"""Market Price Index: our price relative to the median competitor price (100 = on par)."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from statistics import mean, median
from typing import Any
from uuid import UUID

from apps.catalog.models import CompetitorListing, Product


def compute_index() -> dict[str, Any]:
    prices: dict[UUID, list[Decimal]] = defaultdict(list)
    for listing in (
        CompetitorListing.objects.filter(is_active=True, last_price__isnull=False)
        .exclude(last_in_stock=False)
    ):  # fmt: skip
        if listing.last_price is not None:
            prices[listing.product_id].append(listing.last_price)

    rows: list[dict[str, Any]] = []
    for product in Product.objects.filter(pk__in=list(prices)).order_by("sku"):
        market = median(prices[product.pk])
        rows.append(
            {
                "sku": product.sku,
                "title": product.title,
                "category": product.category,
                "our_price": product.our_price,
                "market_median": market,
                "competitors": len(prices[product.pk]),
                "index": round(float(product.our_price / market * 100), 1),
            }
        )

    by_category: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_category[row["category"]].append(row["index"])
    return {
        "overall": round(mean(r["index"] for r in rows), 1) if rows else None,
        "categories": [
            {"category": name, "index": round(mean(values), 1), "products": len(values)}
            for name, values in sorted(by_category.items())
        ],
        "products": rows,
    }
