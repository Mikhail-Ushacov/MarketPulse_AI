"""Match suggestions, market price index and long-range price history."""

from __future__ import annotations

from uuid import UUID

from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.market_index import compute_index
from apps.catalog.models import CompetitorListing, MatchSuggestion, PriceDailyAggregate
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.common.permissions import IsAdminRole, IsOperatorOrAdmin


class MatchSuggestionSerializer(serializers.ModelSerializer[MatchSuggestion]):
    sku = serializers.CharField(source="product.sku", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    competitor_name = serializers.CharField(source="competitor.name", read_only=True)

    class Meta:
        model = MatchSuggestion
        fields = (
            "id", "sku", "product_title", "competitor_name", "scraped_title", "url", "price",
            "confidence", "status", "created_at",
        )  # fmt: skip
        read_only_fields = fields


class SuggestionStateError(DomainError):
    status_code = 409
    code = "SUGGESTION_ALREADY_DECIDED"
    title = "Suggestion was already decided"


class MatchSuggestionViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[MatchSuggestion],
):
    """Review products found by discovery that look like ours but have no shared SKU."""

    queryset = MatchSuggestion.objects.select_related("product", "competitor")
    serializer_class = MatchSuggestionSerializer
    filterset_fields = ("status", "competitor", "product")

    def get_permissions(self) -> list[BasePermission]:
        if self.action in {"confirm", "reject"}:
            return [IsAdminRole()]
        return [IsOperatorOrAdmin()]

    @extend_schema(request=None, responses=MatchSuggestionSerializer)
    @action(detail=True, methods=["post"], url_path="confirm")
    @transaction.atomic
    def confirm(self, request: Request, pk: str | None = None) -> Response:
        suggestion = MatchSuggestion.objects.select_for_update().get(pk=self.get_object().pk)
        if suggestion.status != MatchSuggestion.Status.PENDING:
            raise SuggestionStateError()
        CompetitorListing.objects.get_or_create(
            product=suggestion.product,
            competitor=suggestion.competitor,
            url=suggestion.url,
            defaults={
                "scraper_profile": suggestion.scraper_profile,
                "last_price": suggestion.price,
            },
        )
        suggestion.status = MatchSuggestion.Status.CONFIRMED
        suggestion.save(update_fields=["status", "updated_at"])
        record_audit("catalog.match_confirmed", request=request, target=suggestion)
        return Response(MatchSuggestionSerializer(suggestion).data)

    @extend_schema(request=None, responses=MatchSuggestionSerializer)
    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request: Request, pk: str | None = None) -> Response:
        suggestion = self.get_object()
        if suggestion.status != MatchSuggestion.Status.PENDING:
            raise SuggestionStateError()
        suggestion.status = MatchSuggestion.Status.REJECTED
        suggestion.save(update_fields=["status", "updated_at"])
        return Response(MatchSuggestionSerializer(suggestion).data)


class MarketIndexView(APIView):
    """Where our prices sit against the median competitor, per product and category."""

    permission_classes = (IsOperatorOrAdmin,)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        return Response(compute_index())


class DailyAggregateSerializer(serializers.ModelSerializer[PriceDailyAggregate]):
    class Meta:
        model = PriceDailyAggregate
        fields = ("day", "min_price", "max_price", "avg_price", "close_price", "samples")


class ListingDailyHistoryView(APIView):
    """Daily aggregates for a listing; covers the period raw snapshots were already pruned."""

    permission_classes = (IsOperatorOrAdmin,)

    @extend_schema(responses=DailyAggregateSerializer(many=True))
    def get(self, request: Request, pk: UUID) -> Response:
        rows = PriceDailyAggregate.objects.filter(listing_id=pk).order_by("day")
        return Response(DailyAggregateSerializer(rows, many=True).data)
