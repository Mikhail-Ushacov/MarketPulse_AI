"""Role-based and internal service authentication permissions."""

from __future__ import annotations

import hmac
from typing import cast

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import ServiceApiKey, User


def _is_read_only_viewer(request: Request) -> bool:
    """True for the demo VIEWER role on safe methods only."""
    return (
        isinstance(request.user, User)
        and request.user.role == User.Role.VIEWER
        and request.method in SAFE_METHODS
    )


class IsAdminRole(BasePermission):
    """Allow ADMIN users; the read-only VIEWER role may issue safe requests."""

    message = "Admin role is required for this operation."

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not isinstance(request.user, User):
            return False
        return request.user.role == User.Role.ADMIN or _is_read_only_viewer(request)


class IsOperatorOrAdmin(BasePermission):
    """Allow OPERATOR and ADMIN users; VIEWER only for safe (read) requests."""

    message = "Authenticated operator or admin account is required."

    def has_permission(self, request: Request, view: APIView) -> bool:
        if not isinstance(request.user, User):
            return False
        return request.user.role in {User.Role.ADMIN, User.Role.OPERATOR} or _is_read_only_viewer(
            request
        )


class BotServicePermission(BasePermission):
    """Authenticate internal Telegram bot calls via constant-time shared token check.

    WHY: Keeps the aiogram bot completely decoupled from direct SQLite access
    while preventing unauthorized calls to internal `/api/v1/bot/*` endpoints.
    """

    message = "Invalid or missing X-Bot-Service-Token."

    def has_permission(self, request: Request, view: APIView) -> bool:
        expected = getattr(settings, "BOT_SERVICE_TOKEN", "")
        provided = request.headers.get("X-Bot-Service-Token", "")
        if not expected or not provided:
            return False
        return hmac.compare_digest(expected.encode("utf-8"), provided.encode("utf-8"))


class HasScope(BasePermission):
    """Grant access to API keys whose scopes cover the view's `required_scopes`.

    Views either set `required_scopes` or mix in `ApiKeyScopesMixin`.
    Combine with a role class (`IsOperatorOrAdmin | HasScope`) to admit both humans and keys.
    """

    message = "API key lacks the required scope."

    def has_permission(self, request: Request, view: APIView) -> bool:
        key = request.auth
        if not isinstance(key, ServiceApiKey):
            return False
        getter = getattr(view, "get_required_scopes", None)
        required = getter() if callable(getter) else getattr(view, "required_scopes", ())
        if not required:
            return False
        return key.has_scopes(required)


class ApiKeyScopesMixin:
    """Map a viewset's actions to the scopes an API key needs.

    Actions in `scopes_by_action` win; otherwise safe methods need `scopes_read`
    and everything else needs `scopes_write`. Empty scopes mean "not available to keys".
    """

    scopes_read: tuple[str, ...] = ()
    scopes_write: tuple[str, ...] = ()
    scopes_by_action: dict[str, tuple[str, ...]] = {}  # noqa: RUF012

    def get_required_scopes(self) -> tuple[str, ...]:
        action = getattr(self, "action", None)
        if action in self.scopes_by_action:
            return self.scopes_by_action[str(action)]
        method = getattr(getattr(self, "request", None), "method", None)
        return self.scopes_read if method in SAFE_METHODS else self.scopes_write


def either(first: type[BasePermission], second: type[BasePermission]) -> BasePermission:
    """Instantiate `first | second` with a precise return type for `get_permissions()`."""
    return cast(BasePermission, (first | second)())
