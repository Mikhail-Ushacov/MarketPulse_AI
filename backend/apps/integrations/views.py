"""DRF views for webhook CRUD, delivery audit logs, and manual Sheets/Notion exports."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdminRole
from apps.integrations.exceptions import (
    IntegrationDeliveryError,
    IntegrationNotConfiguredError,
)
from apps.integrations.models import IntegrationDeliveryLog, WebhookEndpoint
from apps.integrations.serializers import (
    GoogleSheetsExportResultSerializer,
    IntegrationDeliveryLogSerializer,
    NotionDigestResultSerializer,
    WebhookEndpointSerializer,
)
from apps.integrations.services.google_sheets_service import export_price_matrix_to_sheets
from apps.integrations.services.notion_service import publish_market_digest_to_notion
from apps.integrations.services.webhook_service import deliver_to_endpoint


class WebhookEndpointViewSet(viewsets.ModelViewSet[WebhookEndpoint]):
    """Admin CRUD + live ping endpoint for HMAC-SHA256 webhooks."""

    queryset = WebhookEndpoint.objects.all()
    serializer_class = WebhookEndpointSerializer
    permission_classes = (IsAdminRole,)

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
        try:
            result = export_price_matrix_to_sheets()
        except IntegrationNotConfiguredError as exc:
            return Response(
                {
                    "code": "INTEGRATION_NOT_CONFIGURED",
                    "provider": exc.provider,
                    "missing_env_vars": exc.missing_env_vars,
                    "detail": str(exc),
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except IntegrationDeliveryError as exc:
            return Response(
                {"code": "INTEGRATION_DELIVERY_ERROR", "detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(result)


class NotionDigestExportView(APIView):
    """Trigger immediate creation of an open-incidents digest page in Notion."""

    permission_classes = (IsAdminRole,)

    @extend_schema(request=None, responses={200: NotionDigestResultSerializer})
    def post(self, request: Request) -> Response:
        try:
            result = publish_market_digest_to_notion()
        except IntegrationNotConfiguredError as exc:
            return Response(
                {
                    "code": "INTEGRATION_NOT_CONFIGURED",
                    "provider": exc.provider,
                    "missing_env_vars": exc.missing_env_vars,
                    "detail": str(exc),
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except IntegrationDeliveryError as exc:
            return Response(
                {"code": "INTEGRATION_DELIVERY_ERROR", "detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(result)