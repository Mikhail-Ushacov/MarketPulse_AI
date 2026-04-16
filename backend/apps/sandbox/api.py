"""Admin API for sandbox fault injection and the webhook sink inspector."""

from __future__ import annotations

from typing import Any, cast

import httpx
from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.common.permissions import IsAdminRole
from apps.sandbox.chaos import PRESETS, apply_preset, get_config, reset_target
from apps.sandbox.models import ChaosConfig, WebhookSinkEvent
from apps.sandbox.serializers import (
    ChaosConfigSerializer,
    ChaosPresetInputSerializer,
    ChaosPresetSerializer,
    ReplayResultSerializer,
    WebhookSinkEventSerializer,
)


class ChaosConfigViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet[ChaosConfig],
):
    """Per-target fault injection. Targets are addressed by name, e.g. `TECHBAZAAR`."""

    serializer_class = ChaosConfigSerializer
    permission_classes = (IsAdminRole,)
    lookup_field = "target"
    pagination_class = None
    http_method_names = ("get", "patch", "post", "head", "options")

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ChaosConfig.objects.none()
        for target in ChaosConfig.Target.values:
            get_config(target)
        return ChaosConfig.objects.all()

    def perform_update(self, serializer: Any) -> None:
        before = {f: getattr(serializer.instance, f) for f in serializer.fields}
        config = serializer.save(updated_by=cast(User, self.request.user))
        changed = {
            f: {"from": before[f], "to": getattr(config, f)}
            for f in serializer.validated_data
            if before[f] != getattr(config, f)
        }
        record_audit(
            "sandbox.chaos.updated",
            request=self.request,
            metadata={"target": config.target, "changes": changed},
        )

    @extend_schema(responses=ChaosPresetSerializer(many=True))
    @action(detail=False, methods=["get"], url_path="presets")
    def presets(self, request: Request) -> Response:
        return Response([{"key": key, "name": value["label"]} for key, value in PRESETS.items()])

    @extend_schema(request=ChaosPresetInputSerializer, responses=ChaosConfigSerializer(many=True))
    @action(detail=False, methods=["post"], url_path="apply-preset", url_name="apply-preset")
    def apply_preset_action(self, request: Request) -> Response:
        serializer = ChaosPresetInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        name = serializer.validated_data["preset"]
        configs = apply_preset(name, updated_by=cast(User, request.user))
        record_audit("sandbox.chaos.preset", request=request, metadata={"preset": name})
        return Response(ChaosConfigSerializer(configs, many=True).data)

    @extend_schema(request=None, responses=ChaosConfigSerializer)
    @action(detail=True, methods=["post"], url_path="reset")
    def reset(self, request: Request, target: str | None = None) -> Response:
        config = self.get_object()
        reset_target(config.target)
        config.refresh_from_db()
        record_audit("sandbox.chaos.reset", request=request, metadata={"target": config.target})
        return Response(ChaosConfigSerializer(config).data)


class WebhookSinkEventViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[WebhookSinkEvent],
):
    """Inspect what the sink received, including rejected and failed attempts."""

    queryset = WebhookSinkEvent.objects.select_related("endpoint")
    serializer_class = WebhookSinkEventSerializer
    permission_classes = (IsAdminRole,)
    filterset_fields = ("signature_valid", "endpoint", "event_name", "response_status")
    search_fields = ("event_name", "delivery_id", "body")

    @extend_schema(request=None, responses={204: None})
    @action(detail=False, methods=["post"], url_path="clear")
    def clear(self, request: Request) -> Response:
        deleted, _ = WebhookSinkEvent.objects.all().delete()
        record_audit("sandbox.sink.cleared", request=request, metadata={"deleted": deleted})
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=ReplayResultSerializer)
    @action(detail=True, methods=["post"], url_path="replay")
    def replay(self, request: Request, pk: str | None = None) -> Response:
        """Resend the stored request unchanged to prove replay protection works.

        The original timestamp and signature are reused, so once the five-minute window
        has passed the sink must answer 401.
        """
        event = self.get_object()
        if event.endpoint_id is None:
            raise DomainError("The endpoint of this event no longer exists.")
        base = str(getattr(settings, "SANDBOX_BASE_URL", "http://127.0.0.1:8000")).rstrip("/")
        headers = {"Content-Type": "application/json", **event.headers}
        try:
            response = httpx.post(
                f"{base}/sandbox/webhook-sink/{event.endpoint_id}/",
                content=event.body.encode("utf-8"),
                headers=headers,
                timeout=10.0,
            )
        except httpx.RequestError as exc:
            raise DomainError(f"Sink is unreachable: {exc}") from exc
        detail = response.json().get("detail", "accepted") if response.content else ""
        return Response({"status": response.status_code, "detail": detail})
