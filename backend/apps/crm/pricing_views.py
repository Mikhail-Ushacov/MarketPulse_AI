"""API for price change approvals and repricing rules."""

from __future__ import annotations

from dataclasses import asdict
from typing import cast

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.common.audit import record_audit
from apps.common.idempotency import idempotent
from apps.common.permissions import IsAdminRole, IsOperatorOrAdmin
from apps.crm.models import PriceChangeLog, RepricingRule
from apps.crm.pricing_serializers import (
    PriceChangeDecisionSerializer,
    PriceChangeLogSerializer,
    PriceChangeProposeSerializer,
    RepricingRuleSerializer,
    RulePreviewSerializer,
)
from apps.crm.repricing import (
    approve_price_change,
    preview_rule,
    propose_price_change,
    reject_price_change,
    rollback_price_change,
    run_rule,
)


class PriceChangeViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[PriceChangeLog],
):
    """Review the repricing queue. Operators propose; admins approve, reject and roll back."""

    serializer_class = PriceChangeLogSerializer
    filterset_fields = ("status", "source", "product")
    ordering_fields = ("created_at",)
    search_fields = ("product__sku", "product__title")

    def get_queryset(self) -> QuerySet[PriceChangeLog]:
        return PriceChangeLog.objects.select_related("product", "requested_by", "decided_by")

    def get_permissions(self) -> list[BasePermission]:
        if self.action in {"approve", "reject", "rollback"}:
            return [IsAdminRole()]
        return [IsOperatorOrAdmin()]

    @extend_schema(request=PriceChangeProposeSerializer, responses={201: PriceChangeLogSerializer})
    @action(detail=False, methods=["post"], url_path="propose")
    @idempotent
    def propose(self, request: Request) -> Response:
        data = PriceChangeProposeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        change = propose_price_change(
            v["product"],
            v["new_price"],
            source=v["source"],
            actor=cast(User, request.user),
            reason=v["reason"],
            incident=v.get("incident"),
        )
        record_audit("price.proposed", request=request, target=change)
        return Response(PriceChangeLogSerializer(change).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=PriceChangeDecisionSerializer, responses=PriceChangeLogSerializer)
    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request: Request, pk: str | None = None) -> Response:
        data = PriceChangeDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        change = approve_price_change(
            self.get_object(),
            actor=cast(User, request.user),
            override=data.validated_data["margin_override"],
            reason=data.validated_data["reason"],
        )
        return Response(PriceChangeLogSerializer(change).data)

    @extend_schema(request=PriceChangeDecisionSerializer, responses=PriceChangeLogSerializer)
    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request: Request, pk: str | None = None) -> Response:
        data = PriceChangeDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        change = reject_price_change(
            self.get_object(), actor=cast(User, request.user), reason=data.validated_data["reason"]
        )
        return Response(PriceChangeLogSerializer(change).data)

    @extend_schema(request=None, responses=PriceChangeLogSerializer)
    @action(detail=True, methods=["post"], url_path="rollback")
    def rollback(self, request: Request, pk: str | None = None) -> Response:
        change = rollback_price_change(self.get_object(), actor=cast(User, request.user))
        return Response(PriceChangeLogSerializer(change).data)


class RepricingRuleViewSet(viewsets.ModelViewSet[RepricingRule]):
    """Pricing strategies. Previewing is safe for operators; saving and running need an admin."""

    queryset = RepricingRule.objects.all()
    serializer_class = RepricingRuleSerializer

    def get_permissions(self) -> list[BasePermission]:
        if self.action in {"list", "retrieve", "preview"}:
            return [IsOperatorOrAdmin()]
        return [IsAdminRole()]

    @extend_schema(request=None, responses=RulePreviewSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="preview", pagination_class=None)
    def preview(self, request: Request, pk: str | None = None) -> Response:
        rows = [{**asdict(p), "changes": p.changes} for p in preview_rule(self.get_object())]
        serializer = RulePreviewSerializer(instance=rows, many=True)  # type: ignore[arg-type]
        return Response(serializer.data)

    @extend_schema(request=None, responses=PriceChangeLogSerializer(many=True))
    @action(detail=True, methods=["post"], url_path="run")
    def run(self, request: Request, pk: str | None = None) -> Response:
        created = run_rule(self.get_object(), actor=cast(User, request.user))
        return Response(
            PriceChangeLogSerializer(created, many=True).data, status=status.HTTP_201_CREATED
        )
