"""Read-only API viewset for browsing historical AI recommendations."""

from __future__ import annotations

from rest_framework import viewsets

from apps.ai_advisor.models import AIRecommendation
from apps.ai_advisor.serializers import AIRecommendationSerializer
from apps.common.permissions import IsOperatorOrAdmin


class AIRecommendationViewSet(viewsets.ReadOnlyModelViewSet[AIRecommendation]):
    """List or retrieve Gemini recommendations across CRM incidents."""

    queryset = AIRecommendation.objects.select_related("incident", "incident__listing")
    serializer_class = AIRecommendationSerializer
    permission_classes = (IsOperatorOrAdmin,)
    filterset_fields = ("recommended_action", "respects_margin_floor", "model_name")
