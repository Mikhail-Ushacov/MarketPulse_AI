"""Auto-discovered ViewSets & custom export endpoints under /api/v1/integrations/."""

from django.urls import path

from apps.integrations.views import (
    GoogleSheetsExportView,
    IntegrationDeliveryLogViewSet,
    NotionDigestExportView,
    WebhookEndpointViewSet,
)

API_NAMESPACE = "integrations"
URL_PREFIX = "api/v1/integrations/"

VIEWSETS = (
    ("webhooks", WebhookEndpointViewSet, "webhook"),
    ("deliveries", IntegrationDeliveryLogViewSet, "integration-delivery"),
)

urlpatterns = [
    path("export/google-sheets/", GoogleSheetsExportView.as_view(), name="export-google-sheets"),
    path("export/notion-digest/", NotionDigestExportView.as_view(), name="export-notion-digest"),
]
