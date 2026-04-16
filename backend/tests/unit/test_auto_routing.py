"""Unit & integration checks for Django app autodiscovery and unified DRF router."""

from __future__ import annotations

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.urls import reverse
from rest_framework import status
from rest_framework.routers import DefaultRouter
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.common.routing import register_viewsets_into_router
from apps.crm.views import PriceIncidentViewSet


def test_autodiscovered_routes_resolve_expected_paths() -> None:
    assert reverse("api-health") == "/api/v1/health/"
    assert reverse("token-obtain-pair") == "/api/v1/auth/token/"
    assert reverse("sandbox-catalog") == "/sandbox/shop/catalog/"
    assert reverse("product-list") == "/api/v1/catalog/products/"
    assert reverse("scraper-profile-list") == "/api/v1/scrapers/profiles/"
    assert reverse("incident-list") == "/api/v1/crm/incidents/"
    assert reverse("ai-recommendation-list") == "/api/v1/ai/recommendations/"


def test_unified_api_root_and_openapi_schema(
    api_client: APIClient,
    operator_user: User,
) -> None:
    api_client.force_authenticate(user=operator_user)

    root_res = api_client.get("/api/v1/")
    assert root_res.status_code == status.HTTP_200_OK
    assert "catalog/products" in root_res.data
    assert "crm/incidents" in root_res.data
    assert "scrapers/profiles" in root_res.data
    assert "ai/recommendations" in root_res.data

    schema_res = api_client.get(reverse("schema"))
    assert schema_res.status_code == status.HTTP_200_OK


def test_duplicate_basename_or_prefix_raises_improperly_configured() -> None:
    router = DefaultRouter()
    seen_prefixes: set[str] = set()
    seen_basenames: set[str] = set()

    register_viewsets_into_router(
        router,
        namespace="crm",
        viewsets=(("incidents", PriceIncidentViewSet, "incident"),),
        seen_prefixes=seen_prefixes,
        seen_basenames=seen_basenames,
        source_module="apps.crm.urls",
    )

    with pytest.raises(ImproperlyConfigured, match="Duplicate API route prefix"):
        register_viewsets_into_router(
            router,
            namespace="crm",
            viewsets=(("incidents", PriceIncidentViewSet, "incident-dup"),),
            seen_prefixes=seen_prefixes,
            seen_basenames=seen_basenames,
            source_module="apps.other.urls",
        )

    with pytest.raises(ImproperlyConfigured, match="Duplicate DRF basename"):
        register_viewsets_into_router(
            router,
            namespace="crm",
            viewsets=(("incidents-v2", PriceIncidentViewSet, "incident"),),
            seen_prefixes=seen_prefixes,
            seen_basenames=seen_basenames,
            source_module="apps.other.urls",
        )
