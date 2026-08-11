"""Declarative ViewSet registration for /api/v1/catalog/*."""

from django.urls import path

from apps.catalog.import_views import ExcelExportView, ImportJobViewSet
from apps.catalog.insight_views import (
    ListingDailyHistoryView,
    MarketIndexView,
    MatchSuggestionViewSet,
)
from apps.catalog.views import (
    CompetitorListingViewSet,
    CompetitorViewSet,
    PriceSnapshotViewSet,
    ProductViewSet,
)
from apps.catalog.watchlist_views import WatchlistViewSet

API_NAMESPACE = "catalog"
URL_PREFIX = "api/v1/catalog/"

VIEWSETS = (
    ("competitors", CompetitorViewSet, "competitor"),
    ("products", ProductViewSet, "product"),
    ("listings", CompetitorListingViewSet, "listing"),
    ("snapshots", PriceSnapshotViewSet, "snapshot"),
    ("imports", ImportJobViewSet, "import-job"),
    ("matches", MatchSuggestionViewSet, "match-suggestion"),
    ("watchlist", WatchlistViewSet, "watchlist"),
)

urlpatterns = [
    path("export/xlsx/", ExcelExportView.as_view(), name="export-xlsx"),
    path("market-index/", MarketIndexView.as_view(), name="market-index"),
    path("listings/<uuid:pk>/daily/", ListingDailyHistoryView.as_view(), name="listing-daily"),
]
