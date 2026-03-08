"""Sandbox storefronts under /sandbox/ and the control-plane API under /api/v1/sandbox/."""

from django.urls import path

from apps.sandbox.api import ChaosConfigViewSet, WebhookSinkEventViewSet
from apps.sandbox.views import (
    sandbox_catalog_view,
    sandbox_product_json_api,
    sandbox_spa_product_view,
    sandbox_ssr_product_view,
)
from apps.sandbox.views_sink import webhook_sink_view
from apps.sandbox.views_techbazaar import techbazaar_catalog_view, techbazaar_product_view

URL_PREFIX = "sandbox/"
API_NAMESPACE = "sandbox"

VIEWSETS = (
    ("chaos", ChaosConfigViewSet, "chaos"),
    ("sink-events", WebhookSinkEventViewSet, "sink-event"),
)

urlpatterns = [
    # DemoShop
    path("shop/catalog/", sandbox_catalog_view, name="sandbox-catalog"),
    path("shop/ssr/product/<slug:slug>/", sandbox_ssr_product_view, name="sandbox-ssr-product"),
    path("shop/spa/product/<slug:slug>/", sandbox_spa_product_view, name="sandbox-spa-product"),
    path("shop/api/products/<slug:slug>/", sandbox_product_json_api, name="sandbox-product-json"),
    # TechBazaar
    path("techbazaar/catalog/", techbazaar_catalog_view, name="techbazaar-catalog"),
    path("techbazaar/p/<slug:slug>/", techbazaar_product_view, name="techbazaar-product"),
    # Signed webhook receiver
    path("webhook-sink/<uuid:endpoint_id>/", webhook_sink_view, name="webhook-sink"),
]
