"""Declarative ViewSet registration for /api/v1/crm/*."""

from apps.crm.pricing_views import PriceChangeViewSet, RepricingRuleViewSet
from apps.crm.views import PriceIncidentViewSet

API_NAMESPACE = "crm"

VIEWSETS = (
    ("incidents", PriceIncidentViewSet, "incident"),
    ("price-changes", PriceChangeViewSet, "price-change"),
    ("repricing-rules", RepricingRuleViewSet, "repricing-rule"),
)
