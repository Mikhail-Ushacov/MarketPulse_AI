"""DRF viewsets for YAML scraper profiles, validation, discovery, and run logs."""

from __future__ import annotations

from dataclasses import asdict
from typing import cast

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.common.http import etag_response
from apps.common.idempotency import idempotent
from apps.common.permissions import (
    ApiKeyScopesMixin,
    HasScope,
    IsAdminRole,
    IsOperatorOrAdmin,
)
from apps.common.throttling import ActionThrottleMixin
from apps.integrations.services.github_service import push_scraper_yaml_to_github
from apps.scrapers import circuit
from apps.scrapers.batches import launch_batch
from apps.scrapers.healing import apply_proposal, reject_proposal
from apps.scrapers.models import (
    ScrapeBatch,
    ScraperProfile,
    ScrapeRun,
    SelectorHealingProposal,
)
from apps.scrapers.playground import PlaygroundRequest, run_playground
from apps.scrapers.serializers import (
    DiscoveryEnqueueResponseSerializer,
    HealingApproveSerializer,
    ScrapeBatchCreateSerializer,
    ScrapeBatchSerializer,
    ScraperProfileSerializer,
    ScrapeRunSerializer,
    SelectorHealingProposalSerializer,
    SelectorPlaygroundRequestSerializer,
    SelectorPlaygroundResponseSerializer,
    YamlValidationInputSerializer,
    YamlValidationResultSerializer,
)
from apps.scrapers.services import parse_and_validate_yaml
from apps.scrapers.tasks import run_discovery_scrape_task


class ScraperProfileViewSet(ActionThrottleMixin, viewsets.ModelViewSet[ScraperProfile]):
    """Manage YAML scraper configurations and launch bulk Scrapy discovery."""

    queryset = ScraperProfile.objects.select_related("competitor")
    serializer_class = ScraperProfileSerializer
    throttle_scope_by_action = {"run_discovery": "scrape_trigger"}  # noqa: RUF012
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
        parsed, digest = parse_and_validate_yaml(serializer.validated_data["config_yaml"])
        return Response({"valid": True, "config_hash": digest, "engine": parsed.engine})

    @extend_schema(request=None, responses={202: DiscoveryEnqueueResponseSerializer})
    @action(detail=True, methods=["post"], url_path="run-discovery")
    def run_discovery(self, request: Request, pk: str | None = None) -> Response:
        profile = self.get_object()
        if profile.engine != ScraperProfile.Engine.SCRAPY:
            raise DomainError("Discovery runs require a SCRAPY profile.")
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

    @extend_schema(request=None, responses={200: ScraperProfileSerializer})
    @action(detail=True, methods=["post"], url_path="reset-circuit")
    def reset_circuit(self, request: Request, pk: str | None = None) -> Response:
        profile = self.get_object()
        circuit.reset(profile)
        record_audit(
            "scraper.circuit.reset",
            request=request,
            target=profile,
            metadata={"previous_state": profile.circuit_state},
        )
        profile.refresh_from_db()
        return Response(ScraperProfileSerializer(profile).data)

    @extend_schema(request=None, responses={200: dict})
    @action(detail=True, methods=["post"], url_path="push-gitops")
    def push_gitops(self, request: Request, pk: str | None = None) -> Response:
        profile = self.get_object()
        return Response(push_scraper_yaml_to_github(profile))


class ScrapeRunViewSet(viewsets.ReadOnlyModelViewSet[ScrapeRun]):
    """Read-only audit trail of scraper executions and diagnostic artifacts."""

    queryset = ScrapeRun.objects.select_related("profile", "listing")
    serializer_class = ScrapeRunSerializer
    permission_classes = (IsOperatorOrAdmin,)
    filterset_fields = ("status", "triggered_by", "profile")
    ordering_fields = ("created_at", "duration_ms")


class SelectorPlaygroundView(APIView):
    """Evaluate selectors against a tracked competitor page or pasted HTML. Nothing is saved."""

    permission_classes = (IsOperatorOrAdmin,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "playground"

    @extend_schema(
        request=SelectorPlaygroundRequestSerializer,
        responses=SelectorPlaygroundResponseSerializer,
    )
    def post(self, request: Request) -> Response:
        serializer = SelectorPlaygroundRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = run_playground(
            PlaygroundRequest(
                selectors=data["selectors"],
                engine=data["engine"],
                price_source=data["price_source"],
                url=data.get("url"),
                html=data.get("html"),
                wait_for_selector=data.get("wait_for_selector") or None,
            )
        )
        return Response(SelectorPlaygroundResponseSerializer(asdict(result)).data)


class ScrapeBatchViewSet(
    ActionThrottleMixin,
    ApiKeyScopesMixin,
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[ScrapeBatch],
):
    """Launch and follow scrapes for many listings at once."""

    queryset = ScrapeBatch.objects.select_related("created_by")
    serializer_class = ScrapeBatchSerializer
    permission_classes = (IsOperatorOrAdmin | HasScope,)
    scopes_read = ("scrapes:write",)
    scopes_write = ("scrapes:write",)
    throttle_scope_by_action = {"create": "scrape_trigger"}  # noqa: RUF012
    filterset_fields = ("scope",)

    @extend_schema(
        request=ScrapeBatchCreateSerializer,
        responses={201: ScrapeBatchSerializer},
    )
    @idempotent
    def create(self, request: Request, *args: object, **kwargs: object) -> Response:
        serializer = ScrapeBatchCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        batch = launch_batch(
            data["scope"],
            created_by=request.user if isinstance(request.user, User) else None,
            listing_ids=data.get("listing_ids", ()),
            competitor=data.get("competitor"),
            category=data.get("category", ""),
        )
        record_audit(
            "scrape.batch.launched",
            request=request,
            target=batch,
            metadata={"scope": batch.scope, "total": batch.total},
        )
        return Response(
            ScrapeBatchSerializer(batch, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    def retrieve(self, request: Request, *args: object, **kwargs: object) -> Response:
        return etag_response(request, ScrapeBatchSerializer(self.get_object()).data)


class SelectorHealingProposalViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[SelectorHealingProposal],
):
    """Review selector repairs suggested after a layout change. Admins approve or reject."""

    queryset = SelectorHealingProposal.objects.select_related("profile")
    serializer_class = SelectorHealingProposalSerializer
    filterset_fields = ("status", "profile", "source")

    def get_permissions(self) -> list[IsAdminRole | IsOperatorOrAdmin]:
        if self.action in {"approve", "reject"}:
            return [IsAdminRole()]
        return [IsOperatorOrAdmin()]

    @extend_schema(request=HealingApproveSerializer, responses=SelectorHealingProposalSerializer)
    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request: Request, pk: str | None = None) -> Response:
        options = HealingApproveSerializer(data=request.data)
        options.is_valid(raise_exception=True)
        proposal = apply_proposal(
            self.get_object(),
            actor=cast(User, request.user),
            open_pull_request=options.validated_data["open_pull_request"],
        )
        return Response(SelectorHealingProposalSerializer(proposal).data)

    @extend_schema(request=None, responses=SelectorHealingProposalSerializer)
    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request: Request, pk: str | None = None) -> Response:
        proposal = reject_proposal(self.get_object(), actor=cast(User, request.user))
        return Response(SelectorHealingProposalSerializer(proposal).data)
