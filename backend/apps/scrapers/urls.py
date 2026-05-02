"""Declarative ViewSet registration for /api/v1/scrapers/*."""

from django.urls import path

from apps.scrapers.views import (
    ScrapeBatchViewSet,
    ScraperProfileViewSet,
    ScrapeRunViewSet,
    SelectorHealingProposalViewSet,
    SelectorPlaygroundView,
)

API_NAMESPACE = "scrapers"
URL_PREFIX = "api/v1/scrapers/"

VIEWSETS = (
    ("profiles", ScraperProfileViewSet, "scraper-profile"),
    ("runs", ScrapeRunViewSet, "scrape-run"),
    ("batches", ScrapeBatchViewSet, "scrape-batch"),
    ("healing", SelectorHealingProposalViewSet, "selector-healing"),
)

urlpatterns = [
    path("playground/", SelectorPlaygroundView.as_view(), name="selector-playground"),
]
