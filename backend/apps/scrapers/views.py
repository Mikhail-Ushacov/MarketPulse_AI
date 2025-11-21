"""DRF viewsets for YAML scraper profiles, validation, discovery, and run logs."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.common.permissions import IsAdminRole, IsOperatorOrAdmin
from apps.integrations.exceptions import (
    IntegrationDeliveryError,
    IntegrationNotConfiguredError,
)
from apps.integrations.services.github_service import push_scraper_yaml_to_github
from apps.scrapers.exceptions import InvalidScraperConfigError
from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.serializers import (
    DiscoveryEnqueueResponseSerializer,
    ScraperProfileSerializer,
    ScrapeRunSerializer,
    YamlValidationInputSerializer,
    YamlValidationResultSerializer,
)
from apps.scrapers.services import parse_and_validate_yaml
from apps.scrapers.tasks import run_discovery_scrape_task


class ScraperProfileViewSet(viewsets.ModelViewSet[ScraperProfile]):
    """Manage YAML scraper configurations and launch bulk Scrapy discovery."""

    queryset = ScraperProfile.objects.select_related("competitor")
    serializer_class = ScraperProfileSerializer
    filterset_fields = ("engine", "is_enabled", "competitor")
    search_fields = ("slug", "competitor__name")

    def get_permissions(self) -> list[IsAdminRole | IsOperatorOrAdmin]:
        if self.action in {"list", "retrieve"}:
            return [IsOperatorOrAdmin()]
        return [IsAdminRole()]

    @extend_schema(
        request=YamlValidationInputSerializer,
        responses={200: YamlValidationResultSerializer},
    )
    @action(detail=False, methods=["post"], url_path="validate-yaml")
    def validate_yaml(self, request: Request) -> Response:
        serializer = YamlValidationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            parsed, digest = parse_and_validate_yaml(serializer.validated_data["config_yaml"])
        except InvalidScraperConfigError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"valid": True, "config_hash": digest, "engine": parsed.engine})

    @extend_schema(request=None, responses={202: DiscoveryEnqueueResponseSerializer})
    @action(detail=True, methods=["post"], url_path="run-discovery")
    def run_discovery(self, request: Request, pk: str | None = None) -> Response:
        profile = self.get_object()
        if profile.engine != ScraperProfile.Engine.SCRAPY:
            return Response(
                {"detail": "Discovery runs require a SCRAPY profile."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        run = ScrapeRun.objects.create(
            profile=profile,
            triggered_by=ScrapeRun.TriggeredBy.USER,
            status=ScrapeRun.Status.QUEUED,
        )
        run_discovery_scrape_task(str(profile.id), str(run.id))
        return Response(
            {"run_id": run.id, "status": run.status, "profile_id": profile.id},
            status=status.HTTP_202_ACCEPTED,
        )

    @extend_schema(request=None, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="push-gitops")
    def push_gitops(self, request: Request, pk: str | None = None) -> Response:
        profile = self.get_object()
        try:
            result = push_scraper_yaml_to_github(profile)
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


class ScrapeRunViewSet(viewsets.ReadOnlyModelViewSet[ScrapeRun]):
    """Read-only audit trail of scraper executions and diagnostic artifacts."""

    queryset = ScrapeRun.objects.select_related("profile", "listing")
    serializer_class = ScrapeRunSerializer
    permission_classes = (IsOperatorOrAdmin,)
    filterset_fields = ("status", "triggered_by", "profile")
    ordering_fields = ("created_at", "duration_ms")