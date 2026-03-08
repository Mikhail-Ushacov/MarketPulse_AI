"""System health and integration credential readiness endpoints."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class IntegrationReadinessSerializer(serializers.Serializer[dict[str, Any]]):
    configured = serializers.BooleanField()
    missing_env_vars = serializers.ListField(child=serializers.CharField())


class HealthCheckResponseSerializer(serializers.Serializer[dict[str, Any]]):
    status = serializers.ChoiceField(choices=["ok", "degraded"])
    database_vendor = serializers.CharField()
    sqlite_journal_mode = serializers.CharField(allow_null=True)
    integrations = serializers.DictField(child=IntegrationReadinessSerializer())


def inspect_integration_readiness() -> dict[str, dict[str, Any]]:
    """Report which external integrations have required env credentials configured.

    Never returns actual secret values—only boolean readiness and missing key names.
    """
    requirements: dict[str, list[str]] = {
        "gemini": ["GEMINI_API_KEY"],
        "github": ["GITHUB_TOKEN", "GITHUB_REPO"],
        "google_sheets": ["GOOGLE_SERVICE_ACCOUNT_JSON_PATH", "GOOGLE_SHEETS_SPREADSHEET_ID"],
        "notion": ["NOTION_TOKEN", "NOTION_DATABASE_ID"],
        "telegram": ["TELEGRAM_BOT_TOKEN", "BOT_SERVICE_TOKEN"],
    }
    report: dict[str, dict[str, Any]] = {}
    for name, keys in requirements.items():
        missing = [k for k in keys if not getattr(settings, k, "")]
        report[name] = {
            "configured": len(missing) == 0,
            "missing_env_vars": missing,
        }
    return report


class HealthCheckView(APIView):
    """Lightweight liveness & configuration diagnostics endpoint."""

    permission_classes = (AllowAny,)

    @extend_schema(responses=HealthCheckResponseSerializer)
    def get(self, request: Request) -> Response:
        journal_mode: str | None = None
        db_ok = True
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1;")
                if connection.vendor == "sqlite":
                    cursor.execute("PRAGMA journal_mode;")
                    row = cursor.fetchone()
                    journal_mode = str(row[0]) if row else None
        except DatabaseError:
            db_ok = False

        payload = {
            "status": "ok" if db_ok else "degraded",
            "database_vendor": connection.vendor,
            "sqlite_journal_mode": journal_mode,
            "integrations": inspect_integration_readiness(),
        }
        http_code = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(payload, status=http_code)
