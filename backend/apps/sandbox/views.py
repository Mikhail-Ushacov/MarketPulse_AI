"""Views rendering deterministic SSR, SPA and catalog HTML for scrapers (DemoShop)."""

from __future__ import annotations

from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render

from apps.sandbox.chaos import chaos_guarded, is_broken
from apps.sandbox.models import SandboxProduct, Shop


@chaos_guarded("DEMOSHOP")
def sandbox_catalog_view(request: HttpRequest) -> HttpResponse:
    """Render a paginated HTML product catalog (3 items/page) for Scrapy spiders."""
    qs = SandboxProduct.objects.filter(shop=Shop.DEMOSHOP).order_by("sku")
    paginator = Paginator(qs, per_page=3)
    page_obj = paginator.get_page(request.GET.get("page", "1"))
    return render(request, "sandbox/catalog.html", {"page_obj": page_obj})


@chaos_guarded("DEMOSHOP")
def sandbox_ssr_product_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Render a static SSR product page parseable by HTTPX + BeautifulSoup4."""
    product = get_object_or_404(SandboxProduct, slug=slug, shop=Shop.DEMOSHOP)
    return render(
        request,
        "sandbox/product_ssr.html",
        {"product": product, "broken": is_broken(product)},
    )


@chaos_guarded("DEMOSHOP")
def sandbox_spa_product_view(request: HttpRequest, slug: str) -> HttpResponse:
    """Render a JS-hydrated shell page requiring a real headless browser (Playwright)."""
    product = get_object_or_404(SandboxProduct, slug=slug, shop=Shop.DEMOSHOP)
    return render(request, "sandbox/product_spa.html", {"product": product})


@chaos_guarded("DEMOSHOP")
def sandbox_product_json_api(request: HttpRequest, slug: str) -> JsonResponse:
    """JSON endpoint fetched asynchronously by the SPA template after initial page load."""
    product = get_object_or_404(SandboxProduct, slug=slug, shop=Shop.DEMOSHOP)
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
            "broken_selector_mode": is_broken(product),
        }
    )
