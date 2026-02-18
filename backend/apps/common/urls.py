"""System routes: health check at /api/v1/health/, audit trail under /api/v1/ops/."""

from django.urls import path

from apps.common.views import HealthCheckView
from apps.common.viewsets import AuditEventViewSet

URL_PREFIX = "api/v1/"
API_NAMESPACE = "ops"

VIEWSETS = (("audit-events", AuditEventViewSet, "audit-event"),)

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="api-health"),
]
