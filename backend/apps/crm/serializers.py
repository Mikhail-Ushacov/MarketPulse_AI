"""DRF serializers for CRM incidents, notes, transitions, and overview stats."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.ai_advisor.serializers import AIRecommendationSerializer
from apps.crm.models import IncidentNote, PriceIncident


class IncidentNoteSerializer(serializers.ModelSerializer[IncidentNote]):
    author_username = serializers.CharField(source="author.username", read_only=True, default="")

    class Meta:
        model = IncidentNote
        fields = ("id", "incident", "author", "author_username", "note_type", "body", "created_at")
        read_only_fields = (
            "id",
            "incident",
            "author",
            "author_username",
            "note_type",
            "created_at",
        )


class IncidentNoteCreateSerializer(serializers.Serializer[dict[str, Any]]):
    body = serializers.CharField(min_length=1, max_length=2000)


class IncidentTransitionSerializer(serializers.Serializer[dict[str, Any]]):
    status = serializers.ChoiceField(choices=PriceIncident.Status.choices)
    comment = serializers.CharField(required=False, allow_blank=True, default="")


class PriceIncidentListSerializer(serializers.ModelSerializer[PriceIncident]):
    product_sku = serializers.CharField(source="listing.product.sku", read_only=True)
    product_title = serializers.CharField(source="listing.product.title", read_only=True)
    competitor_name = serializers.CharField(source="listing.competitor.name", read_only=True)
    assigned_to_username = serializers.CharField(
        source="assigned_to.username",
        read_only=True,
        default="",
    )
    has_ai_recommendation = serializers.SerializerMethodField()

    class Meta:
        model = PriceIncident
        fields = (
            "id",
            "listing",
            "product_sku",
            "product_title",
            "competitor_name",
            "incident_type",
            "status",
            "severity",
            "assigned_to",
            "assigned_to_username",
            "title",
            "price_delta_pct",
            "competitor_price",
            "our_price_at_trigger",
            "has_ai_recommendation",
            "resolved_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_has_ai_recommendation(self, obj: PriceIncident) -> bool:
        return hasattr(obj, "ai_recommendation")


class PriceIncidentDetailSerializer(PriceIncidentListSerializer):
    notes = IncidentNoteSerializer(many=True, read_only=True)
    ai_recommendation = AIRecommendationSerializer(read_only=True, allow_null=True, required=False)
    listing_url = serializers.CharField(source="listing.url", read_only=True)
    screenshot_url = serializers.SerializerMethodField()

    class Meta:
        model = PriceIncident
        fields = (
            *PriceIncidentListSerializer.Meta.fields,
            "summary",
            "listing_url",
            "trigger_snapshot",
            "trigger_run",
            "screenshot_url",
            "notes",
            "ai_recommendation",
        )
        read_only_fields = fields

    def get_screenshot_url(self, obj: PriceIncident) -> str | None:
        if obj.trigger_snapshot and obj.trigger_snapshot.screenshot_path:
            return f"/media/{obj.trigger_snapshot.screenshot_path}"
        if obj.trigger_run and obj.trigger_run.screenshot_path:
            return f"/media/{obj.trigger_run.screenshot_path}"
        return None


class PriceIncidentAssignSerializer(serializers.ModelSerializer[PriceIncident]):
    class Meta:
        model = PriceIncident
        fields = ("assigned_to", "severity")


class IncidentStatsSerializer(serializers.Serializer[dict[str, Any]]):
    total_open = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_severity = serializers.DictField(child=serializers.IntegerField())
