"""Role-based and internal service authentication permissions."""

from __future__ import annotations

import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.accounts.models import User


class IsAdminRole(BasePermission):
    """Allow access strictly to authenticated users with the ADMIN role."""

    message = "Admin role is required for this operation."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return isinstance(request.user, User) and request.user.role == User.Role.ADMIN


class IsOperatorOrAdmin(BasePermission):
    """Allow access to authenticated OPERATOR or ADMIN users."""

    message = "Authenticated operator or admin account is required."

    def has_permission(self, request: Request, view: APIView) -> bool:
        return isinstance(request.user, User) and request.user.role in {
            User.Role.ADMIN,
            User.Role.OPERATOR,
        }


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