"""Views rendering deterministic SSR, SPA, and paginated catalog HTML for scrapers."""

from __future__ import annotations

from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render

from apps.sandbox.models import SandboxProduct


def sandbox_catalog_view(request: HttpRequest) -> HttpResponse:
    """Render a paginated HTML product catalog (3 items/page) for Scrapy spiders."""
    qs = SandboxProduct.objects.order_by("sku")
    paginator = Paginator(qs, per_page=3)
    page_obj = paginator.get_page(request.GET.get("page", "1"))
    return render(
        request,
        "sandbox/catalog.html",
        {"page_obj": page_obj},
    )


def sandbox_ssr_product_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Render a static SSR product page parseable by HTTPX + BeautifulSoup4."""
    product = get_object_or_404(SandboxProduct, slug=slug)
    return render(
        request,
        "sandbox/product_ssr.html",
        {"product": product},
    )


def sandbox_spa_product_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Render a JS-hydrated shell page requiring a real headless browser (Playwright)."""
    product = get_object_or_404(SandboxProduct, slug=slug)
    return render(
        request,
        "sandbox/product_spa.html",
        {"product": product},
    )


def sandbox_product_json_api(request: HttpRequest, slug: str) -> JsonResponse:
    """JSON endpoint fetched asynchronously by the SPA template after initial page load."""
    product = get_object_or_404(SandboxProduct, slug=slug)
    return JsonResponse(
        {
            "sku": product.sku,
            "slug": product.slug,
            "title": product.title,
            "category": product.category,
            "price": str(product.price),
            "old_price": str(product.old_price) if product.old_price is not None else None,
            "currency": product.currency,
            "in_stock": product.in_stock,
            "rating": str(product.rating),
            "reviews": product.reviews_json,
            "broken_selector_mode": product.broken_selector_mode,
        }
    )