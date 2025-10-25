"""Catalog routes mounted under /api/v1/catalog/."""

from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.catalog.views import CompetitorListingViewSet, CompetitorViewSet, ProductViewSet

router = DefaultRouter()
router.register("competitors", CompetitorViewSet, basename="competitor")
router.register("products", ProductViewSet, basename="product")
router.register("listings", CompetitorListingViewSet, basename="listing")

urlpatterns = [
    path("", include(router.urls)),
]