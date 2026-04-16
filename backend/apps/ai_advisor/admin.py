"""Admin registration for Gemini AI recommendations."""

from django.contrib import admin

from apps.ai_advisor.models import AIRecommendation


@admin.register(AIRecommendation)
class AIRecommendationAdmin(admin.ModelAdmin[AIRecommendation]):
    list_display = (
        "incident",
        "recommended_action",
        "suggested_price",
        "respects_margin_floor",
        "confidence",
        "model_name",
    )
    list_filter = ("recommended_action", "respects_margin_floor", "model_name")
