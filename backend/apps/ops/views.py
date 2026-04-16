"""Metrics endpoints for the dashboard (JSON) and for Prometheus (text)."""

from __future__ import annotations

import hmac

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.http import etag_response
from apps.common.permissions import IsOperatorOrAdmin
from apps.ops.metrics import build_metrics
from apps.ops.prometheus import render


class MetricsView(APIView):
    """JSON snapshot behind the dashboard's Ops page."""

    permission_classes = (IsOperatorOrAdmin,)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request: Request) -> Response:
        now = timezone.now()
        # `generated_at` would change every request and defeat the ETag, so it is left out
        # of the validator and only the measurements decide whether the client is current.
        metrics = build_metrics(now)
        metrics.pop("generated_at")
        return etag_response(request, metrics)


def prometheus_metrics(request: HttpRequest) -> HttpResponse:
    """`/metrics`. Needs `METRICS_TOKEN`; without one it is only served while DEBUG is on."""
    token = str(getattr(settings, "METRICS_TOKEN", ""))
    if token:
        presented = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(presented.encode(), token.encode()):
            return HttpResponse("Unauthorized", status=401, headers={"WWW-Authenticate": "Bearer"})
    elif not settings.DEBUG:
        raise Http404
    return HttpResponse(
        render(build_metrics(timezone.now())), content_type="text/plain; version=0.0.4"
    )
