"""DRF viewsets for CRM incident triage, transitions, notes, stats, and Gemini AI."""

from __future__ import annotations

from typing import cast

from django.db.models import Count, QuerySet
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from apps.accounts.models import User
from apps.ai_advisor.exceptions import AINotConfiguredError, AIProviderError
from apps.ai_advisor.serializers import AIRecommendationSerializer
from apps.ai_advisor.services import analyze_incident_with_gemini
from apps.common.permissions import IsOperatorOrAdmin
from apps.crm.models import IncidentNote, PriceIncident
from apps.crm.serializers import (
    IncidentNoteCreateSerializer,
    IncidentNoteSerializer,
    IncidentStatsSerializer,
    IncidentTransitionSerializer,
    PriceIncidentAssignSerializer,
    PriceIncidentDetailSerializer,
    PriceIncidentListSerializer,
)
from apps.crm.services import (
    OPEN_STATUSES,
    InvalidIncidentTransitionError,
    transition_incident,
)


class PriceIncidentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet[PriceIncident],
):
    """Triage competitor pricing/stock/selector incidents and invoke Gemini AI."""

    permission_classes = (IsOperatorOrAdmin,)
    filterset_fields = ("status", "severity", "incident_type", "assigned_to", "listing")
    search_fields = ("title", "summary", "listing__product__sku", "listing__product__title")
    ordering_fields = ("created_at", "severity", "price_delta_pct")

    def get_queryset(self) -> QuerySet[PriceIncident]:
        return PriceIncident.objects.select_related(
            "listing__product",
            "listing__competitor",
            "assigned_to",
            "trigger_snapshot",
            "trigger_run",
            "ai_recommendation",
        ).prefetch_related("notes__author")

    def get_serializer_class(self) -> type[BaseSerializer[PriceIncident]]:
        if self.action == "list":
            return PriceIncidentListSerializer
        if self.action in {"update", "partial_update"}:
            return PriceIncidentAssignSerializer
        return PriceIncidentDetailSerializer

    def perform_update(self, serializer: BaseSerializer[PriceIncident]) -> None:
        instance = getattr(serializer, "instance", None)
        old_assignee = instance.assigned_to if isinstance(instance, PriceIncident) else None
        updated = serializer.save()
        if isinstance(updated, PriceIncident) and updated.assigned_to != old_assignee:
            actor = cast(User, self.request.user)
            target = updated.assigned_to.username if updated.assigned_to else "Unassigned"
            IncidentNote.objects.create(
                incident=updated,
                author=actor,
                note_type=IncidentNote.NoteType.ASSIGNMENT,
                body=f"Assigned to {target}.",
            )

    @extend_schema(
        request=IncidentTransitionSerializer,
        responses={200: PriceIncidentDetailSerializer},
    )
    @action(detail=True, methods=["post"], url_path="transition")
    def transition(self, request: Request, pk: str | None = None) -> Response:
        incident = self.get_object()
        serializer = IncidentTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        actor = cast(User, request.user)
        try:
            updated = transition_incident(
                incident,
                new_status=serializer.validated_data["status"],
                actor=actor,
                comment=serializer.validated_data.get("comment", ""),
            )
        except InvalidIncidentTransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PriceIncidentDetailSerializer(updated).data)

    @extend_schema(
        request=IncidentNoteCreateSerializer,
        responses={201: IncidentNoteSerializer},
    )
    @action(detail=True, methods=["post"], url_path="notes")
    def add_note(self, request: Request, pk: str | None = None) -> Response:
        incident = self.get_object()
        serializer = IncidentNoteCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        actor = cast(User, request.user)
        note = IncidentNote.objects.create(
            incident=incident,
            author=actor,
            note_type=IncidentNote.NoteType.COMMENT,
            body=serializer.validated_data["body"],
        )
        return Response(IncidentNoteSerializer(note).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: AIRecommendationSerializer})
    @action(detail=True, methods=["post"], url_path="ai-analyze")
    def ai_analyze(self, request: Request, pk: str | None = None) -> Response:
        incident = self.get_object()
        actor = cast(User, request.user)
        try:
            recommendation = analyze_incident_with_gemini(incident, actor=actor)
        except AINotConfiguredError as exc:
            return Response(
                {"code": "GEMINI_NOT_CONFIGURED", "detail": str(exc)},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except AIProviderError as exc:
            return Response(
                {"code": "GEMINI_API_ERROR", "detail": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(AIRecommendationSerializer(recommendation).data)

    @extend_schema(responses=IncidentStatsSerializer)
    @action(detail=False, methods=["get"], url_path="stats")
    def stats(self, request: Request) -> Response:
        by_status = {
            row["status"]: row["cnt"]
            for row in PriceIncident.objects.values("status").annotate(cnt=Count("id"))
        }
        by_severity = {
            row["severity"]: row["cnt"]
            for row in PriceIncident.objects.filter(status__in=OPEN_STATUSES)
            .values("severity")
            .annotate(cnt=Count("id"))
        }
        total_open = sum(by_status.get(st, 0) for st in OPEN_STATUSES)
        return Response(
            {
                "total_open": total_open,
                "by_status": by_status,
                "by_severity": by_severity,
            }
        )