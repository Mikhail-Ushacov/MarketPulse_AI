"""Serializers for the sandbox control plane (chaos settings and webhook sink inspector)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.sandbox.chaos import PRESETS
from apps.sandbox.models import ChaosConfig, WebhookSinkEvent


class ChaosConfigSerializer(serializers.ModelSerializer[ChaosConfig]):
    class Meta:
        model = ChaosConfig
        fields = (
            "target",
            "latency_ms",
            "error_rate_5xx",
            "max_rpm",
            "captcha_rate",
            "broken_selectors",
            "updated_at",
        )
        read_only_fields = ("target", "updated_at")


class ChaosPresetInputSerializer(serializers.Serializer[dict[str, Any]]):
    preset = serializers.ChoiceField(choices=sorted(PRESETS))


class ChaosPresetSerializer(serializers.Serializer[dict[str, Any]]):
    key = serializers.CharField()
    name = serializers.CharField()


class WebhookSinkEventSerializer(serializers.ModelSerializer[WebhookSinkEvent]):
    endpoint_name = serializers.CharField(source="endpoint.name", read_only=True, default="")

    class Meta:
        model = WebhookSinkEvent
        fields = (
            "id",
            "endpoint",
            "endpoint_name",
            "event_name",
            "delivery_id",
            "headers",
            "body",
            "signature_valid",
            "signature_error",
            "response_status",
            "created_at",
        )
        read_only_fields = fields


class ReplayResultSerializer(serializers.Serializer[dict[str, Any]]):
    status = serializers.IntegerField()
    detail = serializers.CharField()
