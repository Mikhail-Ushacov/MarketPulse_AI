"""TechBazaar: a second storefront with different markup, price format and pagination.

It exists so the scrapers are exercised against more than one layout:
JSON-LD structured data, `1 299,00 ₴` price text, `?p=` pagination and its own
product codes (no shared SKU with the internal catalog).
"""

from __future__ import annotations

import json
from typing import Any

from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from apps.sandbox.chaos import chaos_guarded, is_broken
from apps.sandbox.models import SandboxProduct, Shop

PAGE_SIZE = 4
_IN_STOCK = "https://schema.org/InStock"
_OUT_OF_STOCK = "https://schema.org/OutOfStock"


def build_jsonld(product: SandboxProduct) -> dict[str, Any]:
    """schema.org Product document embedded in the page for crawlers."""
    offer: dict[str, Any] = {
        "@type": "Offer",
        "price": str(product.price),
        "priceCurrency": product.currency,
        "availability": _IN_STOCK if product.in_stock else _OUT_OF_STOCK,
    }
    if product.old_price is not None:
        offer["priceSpecification"] = [
            {
                "@type": "UnitPriceSpecification",
                "priceType": "https://schema.org/ListPrice",
                "price": str(product.old_price),
                "priceCurrency": product.currency,
            }
        ]
    document: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": product.title,
        "sku": product.sku,
        "brand": {"@type": "Brand", "name": product.brand},
        "offers": offer,
        "aggregateRating": {
            "@type": "AggregateRating",
            "ratingValue": str(product.rating),
            "reviewCount": len(product.reviews_json),
        },
        "review": [
            {
                "@type": "Review",
                "author": {"@type": "Person", "name": review.get("author", "")},
                "reviewRating": {"@type": "Rating", "ratingValue": review.get("rating", 0)},
                "reviewBody": review.get("text", ""),
            }
            for review in product.reviews_json
        ],
    }
    return document


@chaos_guarded("TECHBAZAAR")
def techbazaar_catalog_view(request: HttpRequest) -> HttpResponse:
    qs = SandboxProduct.objects.filter(shop=Shop.TECHBAZAAR).order_by("sku")
    page_obj = Paginator(qs, per_page=PAGE_SIZE).get_page(request.GET.get("p", "1"))
    return render(request, "sandbox/techbazaar/catalog.html", {"page_obj": page_obj})


@chaos_guarded("TECHBAZAAR")
def techbazaar_product_view(request: HttpRequest, slug: str) -> HttpResponse:
    product = get_object_or_404(SandboxProduct, slug=slug, shop=Shop.TECHBAZAAR)
    # `</` is escaped so a title can never close the script element early.
    jsonld = json.dumps(build_jsonld(product), ensure_ascii=False).replace("</", "<\\/")
    return render(
        request,
        "sandbox/techbazaar/product.html",
        {"product": product, "jsonld": jsonld, "broken": is_broken(product)},
    )
