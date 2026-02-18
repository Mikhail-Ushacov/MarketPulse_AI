"""DRF viewsets for catalog products, competitor listings, and price snapshots."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product
from apps.catalog.serializers import (
    CompetitorListingSerializer,
    CompetitorSerializer,
    EnqueuedScrapeResponseSerializer,
    PriceSnapshotSerializer,
    ProductSerializer,
)
from apps.common.permissions import (
    ApiKeyScopesMixin,
    HasScope,
    IsAdminRole,
    IsOperatorOrAdmin,
    either,
)
from apps.common.throttling import ActionThrottleMixin
from apps.scrapers.models import ScrapeRun
from apps.scrapers.tasks import run_listing_scrape_task


class CompetitorViewSet(ApiKeyScopesMixin, viewsets.ModelViewSet[Competitor]):
    """CRUD API for tracked competitor domains."""

    queryset = Competitor.objects.all()
    serializer_class = CompetitorSerializer
    search_fields = ("name", "slug")

    scopes_read = ("catalog:read",)
    scopes_write = ("catalog:write",)

    def get_permissions(self) -> list[BasePermission]:
        if self.action in {"create", "update", "partial_update", "destroy"}:
            return [either(IsAdminRole, HasScope)]
        return [either(IsOperatorOrAdmin, HasScope)]


class ProductViewSet(ApiKeyScopesMixin, viewsets.ModelViewSet[Product]):
    """CRUD API for internal SKUs with nested competitor listing summaries."""

    queryset = Product.objects.prefetch_related(
        "listings__competitor",
        "listings__scraper_profile",
    )
    serializer_class = ProductSerializer
    filterset_fields = ("category", "currency")
    search_fields = ("sku", "title", "category")
    ordering_fields = ("sku", "our_price", "created_at")

    scopes_read = ("catalog:read",)
    scopes_write = ("catalog:write",)

    def get_permissions(self) -> list[BasePermission]:
        if self.action in {"create", "update", "partial_update", "destroy"}:
            return [either(IsAdminRole, HasScope)]
        return [either(IsOperatorOrAdmin, HasScope)]


class CompetitorListingViewSet(
    ActionThrottleMixin, ApiKeyScopesMixin, viewsets.ModelViewSet[CompetitorListing]
):
    """Manage competitor URL bindings, retrieve price history, and trigger scrapes."""

    queryset = CompetitorListing.objects.select_related(
        "product",
        "competitor",
        "scraper_profile",
    )
    serializer_class = CompetitorListingSerializer
    filterset_fields = ("competitor", "product", "is_active", "last_in_stock")
    search_fields = ("product__sku", "product__title", "url")
    ordering_fields = ("last_price", "last_checked_at", "created_at")
    permission_classes = (IsOperatorOrAdmin | HasScope,)
    scopes_read = ("catalog:read",)
    scopes_write = ("catalog:write",)
    scopes_by_action = {"scrape_now": ("scrapes:write",)}  # noqa: RUF012
    throttle_scope_by_action = {"scrape_now": "scrape_trigger"}  # noqa: RUF012

    @extend_schema(responses=PriceSnapshotSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="snapshots", pagination_class=None)
    def snapshots(self, request: Request, pk: str | None = None) -> Response:
        listing = self.get_object()
        qs = PriceSnapshot.objects.filter(listing=listing).order_by("-scraped_at")[:90]
        serializer = PriceSnapshotSerializer(qs, many=True)
        return Response(serializer.data)

    @extend_schema(request=None, responses={202: EnqueuedScrapeResponseSerializer})
    @action(detail=True, methods=["post"], url_path="scrape-now")
    def scrape_now(self, request: Request, pk: str | None = None) -> Response:
        listing = self.get_object()
        run = ScrapeRun.objects.create(
            profile=listing.scraper_profile,
            listing=listing,
            triggered_by=ScrapeRun.TriggeredBy.USER,
            status=ScrapeRun.Status.QUEUED,
        )
        run_listing_scrape_task(str(listing.id), str(run.id))
        return Response(
            {"run_id": run.id, "status": run.status, "listing_id": listing.id},
            status=status.HTTP_202_ACCEPTED,
        )