"""Declarative ViewSet registration for /api/v1/catalog/*."""

from apps.catalog.views import (
    CompetitorListingViewSet,
    CompetitorViewSet,
    PriceSnapshotViewSet,
    ProductViewSet,
)

API_NAMESPACE = "catalog"

VIEWSETS = (
    ("competitors", CompetitorViewSet, "competitor"),
    ("products", ProductViewSet, "product"),
    ("listings", CompetitorListingViewSet, "listing"),
    ("snapshots", PriceSnapshotViewSet, "snapshot"),
)
