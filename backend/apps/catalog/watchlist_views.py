"""Per-user watchlist: SKUs a person follows, each with its own undercut threshold."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, cast

from django.db.models import QuerySet
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.catalog.models import WatchlistItem
from apps.common.permissions import IsOperatorOrAdmin


class WatchlistItemSerializer(serializers.ModelSerializer[WatchlistItem]):
    sku = serializers.CharField(source="product.sku", read_only=True)
    title = serializers.CharField(source="product.title", read_only=True)
    currency = serializers.CharField(source="product.currency", read_only=True)
    our_price = serializers.DecimalField(
        source="product.our_price", max_digits=12, decimal_places=2, read_only=True
    )
    cheapest_price = serializers.SerializerMethodField()
    cheapest_competitor = serializers.SerializerMethodField()
    gap_pct = serializers.SerializerMethodField()
    triggered = serializers.SerializerMethodField()

    class Meta:
        model = WatchlistItem
        fields = (
            "id", "product", "sku", "title", "currency", "our_price", "threshold_pct",
            "cheapest_price", "cheapest_competitor", "gap_pct", "triggered",
        )  # fmt: skip
        read_only_fields = ("id", "sku", "title", "currency", "our_price")

    def _cheapest(self, obj: WatchlistItem) -> Any:
        priced = [
            listing
            for listing in obj.product.listings.all()
            if listing.is_active and listing.last_price is not None
        ]
        return min(priced, key=lambda listing: listing.last_price, default=None)  # type: ignore[arg-type, return-value]

    def get_cheapest_price(self, obj: WatchlistItem) -> float | None:
        cheapest = self._cheapest(obj)
        return float(cheapest.last_price) if cheapest else None

    def get_cheapest_competitor(self, obj: WatchlistItem) -> str | None:
        cheapest = self._cheapest(obj)
        return cheapest.competitor.name if cheapest else None

    def get_gap_pct(self, obj: WatchlistItem) -> float | None:
        """Positive means the cheapest competitor is below our price."""
        cheapest = self._cheapest(obj)
        if cheapest is None or not obj.product.our_price:
            return None
        gap = (obj.product.our_price - cheapest.last_price) / obj.product.our_price * 100
        return round(float(gap), 2)

    def get_triggered(self, obj: WatchlistItem) -> bool:
        gap = self.get_gap_pct(obj)
        return gap is not None and Decimal(str(gap)) >= obj.threshold_pct


class WatchlistViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet[WatchlistItem],
):
    """The caller's own watchlist. Other users' items are never visible."""

    serializer_class = WatchlistItemSerializer
    permission_classes = (IsOperatorOrAdmin,)
    pagination_class = None
    http_method_names = ("get", "post", "patch", "delete", "head", "options")

    def get_queryset(self) -> QuerySet[WatchlistItem]:
        return (
            WatchlistItem.objects.filter(user=cast(User, self.request.user))
            .prefetch_related("product__listings__competitor")
            .select_related("product")
        )

    def perform_create(self, serializer: serializers.BaseSerializer[WatchlistItem]) -> None:
        user = cast(User, self.request.user)
        if WatchlistItem.objects.filter(
            user=user, product=serializer.validated_data["product"]
        ).exists():
            raise ValidationError({"product": "This SKU is already on your watchlist."})
        serializer.save(user=user)
