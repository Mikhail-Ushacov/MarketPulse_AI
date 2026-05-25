"""DRF serializers for webhooks, delivery logs, and manual integration exports."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.integrations.models import IntegrationDeliveryLog, WebhookEndpoint


class WebhookEndpointSerializer(serializers.ModelSerializer[WebhookEndpoint]):
    secret_key = serializers.CharField(write_only=True, required=False)
    secret_preview = serializers.SerializerMethodField()

    class Meta:
        model = WebhookEndpoint
        fields = (
            "id",
            "name",
            "target_url",
            "secret_key",
            "secret_preview",
            "subscribed_events",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "secret_preview", "created_at", "updated_at")

    def get_secret_preview(self, obj: WebhookEndpoint) -> str:
        if len(obj.secret_key) < 8:
            return "****"
        return f"{obj.secret_key[:4]}...{obj.secret_key[-4:]}"


class IntegrationDeliveryLogSerializer(serializers.ModelSerializer[IntegrationDeliveryLog]):
    class Meta:
        model = IntegrationDeliveryLog
        fields = (
            "id",
            "provider",
            "event_name",
            "target",
            "status",
            "http_status",
            "attempts",
            "request_payload",
            "response_excerpt",
            "latency_ms",
            "created_at",
        )
        read_only_fields = fields


class GoogleSheetsExportResultSerializer(serializers.Serializer[dict[str, Any]]):
    rows_exported = serializers.IntegerField()
    spreadsheet_url = serializers.URLField()


class NotionDigestResultSerializer(serializers.Serializer[dict[str, Any]]):
    page_id = serializers.CharField()
    page_url = serializers.CharField()
    incidents_included = serializers.IntegerField()


class SecretRotationSerializer(serializers.Serializer[dict[str, Any]]):
    grace_hours = serializers.IntegerField(min_value=0, max_value=168, default=24)


class SecretRotationResultSerializer(serializers.Serializer[dict[str, Any]]):
    secret_key = serializers.CharField()
    previous_secret_expires_at = serializers.DateTimeField()
