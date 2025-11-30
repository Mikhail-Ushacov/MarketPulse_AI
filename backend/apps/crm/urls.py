"""Declarative ViewSet registration for /api/v1/crm/*."""

from apps.crm.views import PriceIncidentViewSet

API_NAMESPACE = "crm"

VIEWSETS = (
    ("incidents", PriceIncidentViewSet, "incident"),
)