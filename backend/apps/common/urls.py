"""System diagnostic routes auto-mounted under /api/v1/."""

from django.urls import path

from apps.common.views import HealthCheckView

URL_PREFIX = "api/v1/"

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="api-health"),
]