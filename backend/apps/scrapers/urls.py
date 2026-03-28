"""Declarative ViewSet registration for /api/v1/scrapers/*."""

from apps.scrapers.views import ScraperProfileViewSet, ScrapeRunViewSet

API_NAMESPACE = "scrapers"

VIEWSETS = (
    ("profiles", ScraperProfileViewSet, "scraper-profile"),
    ("runs", ScrapeRunViewSet, "scrape-run"),
)
