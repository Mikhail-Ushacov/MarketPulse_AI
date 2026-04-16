"""Helper for writing audit trail entries from views and services."""

from __future__ import annotations

from typing import Any

from django.db.models import Model
from rest_framework.request import Request

from apps.accounts.models import ServiceApiKey, User
from apps.common.models import AuditEvent
from apps.common.request_context import get_request_id


def _client_ip(request: Request) -> str | None:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def record_audit(
    action: str,
    *,
    request: Request | None = None,
    actor: User | None = None,
    target: Model | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Persist an audit event. Pass `request` to capture actor, IP and request id."""
    actor_user: User | None = actor
    label = f"user:{actor.username}" if actor else "system"
    ip: str | None = None

    if request is not None:
        ip = _client_ip(request)
        if isinstance(request.auth, ServiceApiKey):
            label = f"apikey:{request.auth.prefix}"
        elif isinstance(request.user, User):
            actor_user = request.user
            label = f"user:{request.user.username}"

    return AuditEvent.objects.create(
        actor_user=actor_user,
        actor_label=label,
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        metadata=metadata or {},
        ip_address=ip,
        request_id=get_request_id() if get_request_id() != "-" else "",
    )


def actor_identity(request: Request) -> str:
    """Stable string naming who is calling: `user:<pk>`, `apikey:<prefix>` or `anonymous`."""
    if isinstance(request.auth, ServiceApiKey):
        return f"apikey:{request.auth.prefix}"
    if isinstance(request.user, User):
        return f"user:{request.user.pk}"
    return "anonymous"
