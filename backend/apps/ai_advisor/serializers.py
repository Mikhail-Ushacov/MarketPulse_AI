"""DRF serializers for Gemini AIRecommendation records."""

from __future__ import annotations

from rest_framework import serializers

from apps.ai_advisor.models import AIRecommendation


class AIRecommendationSerializer(serializers.ModelSerializer[AIRecommendation]):
    class Meta:
        model = AIRecommendation
        fields = (
            "id",
            "incident",
            "model_name",
            "recommended_action",
            "suggested_price",
            "min_safe_price",
            "respects_margin_floor",
            "sentiment_summary",
            "rationale",
            "confidence",
            "prompt_tokens",
            "output_tokens",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields
