"""Serializers for the audit trail."""

from __future__ import annotations

from rest_framework import serializers

from apps.common.models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer[AuditEvent]):
    class Meta:
        model = AuditEvent
        fields = (
            "id",
            "actor_label",
            "action",
            "target_type",
            "target_id",
            "metadata",
            "ip_address",
            "request_id",
            "created_at",
        )
        read_only_fields = fields
