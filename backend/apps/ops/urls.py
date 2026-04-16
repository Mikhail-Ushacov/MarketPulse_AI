"""Ops endpoints under /api/v1/ops/."""

from django.urls import path

from apps.ops.status_page import PublicStatusView
from apps.ops.views import MetricsView

URL_PREFIX = "api/v1/ops/"

urlpatterns = [
    path("metrics/", MetricsView.as_view(), name="ops-metrics"),
    path("status/", PublicStatusView.as_view(), name="public-status"),
]
