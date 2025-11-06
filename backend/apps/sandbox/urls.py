"""Sandbox Demo Shop routes auto-mounted under /sandbox/shop/."""

from django.urls import path

from apps.sandbox.views import (
    sandbox_catalog_view,
    sandbox_product_json_api,
    sandbox_spa_product_view,
    sandbox_ssr_product_view,
)

URL_PREFIX = "sandbox/shop/"

urlpatterns = [
    path("catalog/", sandbox_catalog_view, name="sandbox-catalog"),
    path("ssr/product/<slug:slug>/", sandbox_ssr_product_view, name="sandbox-ssr-product"),
    path("spa/product/<slug:slug>/", sandbox_spa_product_view, name="sandbox-spa-product"),
    path("api/products/<slug:slug>/", sandbox_product_json_api, name="sandbox-product-json"),
]