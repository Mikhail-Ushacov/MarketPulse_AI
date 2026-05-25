"""DRF views for webhook CRUD, delivery audit logs, and manual Sheets/Notion exports."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.audit import record_audit
from apps.common.permissions import IsAdminRole
from apps.integrations.models import IntegrationDeliveryLog, WebhookEndpoint
from apps.integrations.serializers import (
    GoogleSheetsExportResultSerializer,
    IntegrationDeliveryLogSerializer,
    NotionDigestResultSerializer,
    SecretRotationResultSerializer,
    SecretRotationSerializer,
    WebhookEndpointSerializer,
)
from apps.integrations.services.google_sheets_service import export_price_matrix_to_sheets
from apps.integrations.services.notion_service import publish_market_digest_to_notion
from apps.integrations.services.webhook_service import deliver_to_endpoint, rotate_endpoint_secret


class WebhookEndpointViewSet(viewsets.ModelViewSet[WebhookEndpoint]):
    """Admin CRUD + live ping endpoint for HMAC-SHA256 webhooks."""

    queryset = WebhookEndpoint.objects.all()
    serializer_class = WebhookEndpointSerializer
    permission_classes = (IsAdminRole,)

    @extend_schema(request=SecretRotationSerializer, responses=SecretRotationResultSerializer)
    @action(detail=True, methods=["post"], url_path="rotate-secret")
    def rotate_secret(self, request: Request, pk: str | None = None) -> Response:
        options = SecretRotationSerializer(data=request.data)
        options.is_valid(raise_exception=True)
        endpoint = self.get_object()
        new_secret = rotate_endpoint_secret(
            endpoint, grace_hours=options.validated_data["grace_hours"]
        )
        record_audit("webhook.secret_rotated", request=request, target=endpoint)
        return Response(
            {
                "secret_key": new_secret,
                "previous_secret_expires_at": endpoint.previous_secret_expires_at,
            }
        )

    @extend_schema(request=None, responses={200: IntegrationDeliveryLogSerializer})
    @action(detail=True, methods=["post"], url_path="test-ping")
    def test_ping(self, request: Request, pk: str | None = None) -> Response:
        endpoint = self.get_object()
        delivery = deliver_to_endpoint(
            endpoint,
            event_name="webhook.ping",
            payload={"message": "MarketPulse AI signed webhook test ping."},
            max_attempts=1,
            base_backoff_seconds=0.0,
        )
        return Response(IntegrationDeliveryLogSerializer(delivery).data)


class IntegrationDeliveryLogViewSet(viewsets.ReadOnlyModelViewSet[IntegrationDeliveryLog]):
    """Read-only delivery audit trail across all outbound providers."""

    queryset = IntegrationDeliveryLog.objects.all()
    serializer_class = IntegrationDeliveryLogSerializer
    permission_classes = (IsAdminRole,)
    filterset_fields = ("provider", "status", "event_name")
    ordering_fields = ("created_at", "latency_ms")


class GoogleSheetsExportView(APIView):
    """Trigger immediate export of SKU pricing matrix into Google Sheets."""

    permission_classes = (IsAdminRole,)

    @extend_schema(request=None, responses={200: GoogleSheetsExportResultSerializer})
    def post(self, request: Request) -> Response:
        return Response(export_price_matrix_to_sheets())


class NotionDigestExportView(APIView):
    """Trigger immediate creation of an open-incidents digest page in Notion."""

    permission_classes = (IsAdminRole,)

    @extend_schema(request=None, responses={200: NotionDigestResultSerializer})
    def post(self, request: Request) -> Response:
        return Response(publish_market_digest_to_notion())
