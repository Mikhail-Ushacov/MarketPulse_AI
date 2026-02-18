"""Read-only API over the audit trail (admins only)."""

from __future__ import annotations

from rest_framework import viewsets

from apps.common.models import AuditEvent
from apps.common.permissions import IsAdminRole
from apps.common.serializers import AuditEventSerializer


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet[AuditEvent]):
    queryset = AuditEvent.objects.all()
    serializer_class = AuditEventSerializer
    permission_classes = (IsAdminRole,)
    filterset_fields = ("action", "target_type", "actor_label")
    search_fields = ("action", "actor_label", "target_id")
    ordering_fields = ("created_at",)
