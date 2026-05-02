"""Serializers for price change approvals and repricing rules."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.catalog.models import Product
from apps.crm.models import PriceChangeLog, PriceIncident, RepricingRule


class PriceChangeLogSerializer(serializers.ModelSerializer[PriceChangeLog]):
    sku = serializers.CharField(source="product.sku", read_only=True)
    product_title = serializers.CharField(source="product.title", read_only=True)
    requested_by_username = serializers.CharField(
        source="requested_by.username", read_only=True, default=""
    )
    decided_by_username = serializers.CharField(
        source="decided_by.username", read_only=True, default=""
    )

    class Meta:
        model = PriceChangeLog
        fields = (
            "id", "product", "sku", "product_title", "incident", "rule", "old_price",
            "new_price", "source", "status", "reason", "margin_override",
            "requested_by_username", "decided_by_username", "decided_at", "created_at",
        )  # fmt: skip
        read_only_fields = fields


class PriceChangeProposeSerializer(serializers.Serializer[dict[str, Any]]):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.all())
    new_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    source = serializers.ChoiceField(  # type: ignore[assignment]  # shadows Field.source
        choices=[PriceChangeLog.Source.MANUAL, PriceChangeLog.Source.AI],
        default=PriceChangeLog.Source.MANUAL,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300, default="")
    incident = serializers.PrimaryKeyRelatedField(
        queryset=PriceIncident.objects.all(), required=False, allow_null=True
    )


class PriceChangeDecisionSerializer(serializers.Serializer[dict[str, Any]]):
    margin_override = serializers.BooleanField(default=False)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=300, default="")


class RepricingRuleSerializer(serializers.ModelSerializer[RepricingRule]):
    class Meta:
        model = RepricingRule
        fields = (
            "id", "name", "strategy", "value", "ceiling_price", "category", "sku",
            "is_active", "created_at",
        )  # fmt: skip
        read_only_fields = ("id", "created_at")


class RulePreviewSerializer(serializers.Serializer[dict[str, Any]]):
    sku = serializers.CharField()
    title = serializers.CharField()
    current_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    target_price = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    floor_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    cheapest_competitor = serializers.DecimalField(max_digits=12, decimal_places=2, allow_null=True)
    changes = serializers.BooleanField()
    note = serializers.CharField(allow_blank=True)
