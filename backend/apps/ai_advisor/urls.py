"""Declarative ViewSet registration for /api/v1/ai/*."""

from apps.ai_advisor.views import AIRecommendationViewSet

API_NAMESPACE = "ai"

VIEWSETS = (
    ("recommendations", AIRecommendationViewSet, "ai-recommendation"),
)