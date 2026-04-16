"""Public, unauthenticated status page data: 30-day uptime per scraper profile."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.common.http import etag_response
from apps.scrapers.models import ScraperProfile, ScrapeRun

DAYS = 30
CACHE_KEY = "ops:public-status"
CACHE_SECONDS = 60
_PENDING = (ScrapeRun.Status.QUEUED, ScrapeRun.Status.RUNNING)
_UP = (ScrapeRun.Status.SUCCESS, ScrapeRun.Status.QUARANTINED)


def build_status() -> dict[str, Any]:
    today = timezone.now().date()
    first_day = today - timedelta(days=DAYS - 1)
    rows = (
        ScrapeRun.objects.filter(created_at__date__gte=first_day)
        .exclude(status__in=_PENDING)
        .annotate(day=TruncDate("created_at"))
        .values("profile_id", "day")
        .annotate(total=Count("id"), up=Count("id", filter=Q(status__in=_UP)))
    )
    per_profile: dict[Any, dict[date, tuple[int, int]]] = {}
    for row in rows:
        per_profile.setdefault(row["profile_id"], {})[row["day"]] = (row["total"], row["up"])

    profiles: list[dict[str, Any]] = []
    for profile in ScraperProfile.objects.filter(is_enabled=True).select_related("competitor"):
        buckets = per_profile.get(profile.pk, {})
        days: list[dict[str, Any]] = []
        for offset in range(DAYS):
            day = first_day + timedelta(days=offset)
            total, up = buckets.get(day, (0, 0))
            days.append({"date": day.isoformat(), "total": total, "up": up})
        all_total = sum(d["total"] for d in days)
        all_up = sum(d["up"] for d in days)
        profiles.append(
            {
                "slug": profile.slug,
                "competitor": profile.competitor.name,
                "engine": profile.engine,
                "state": profile.circuit_state,
                "uptime_pct": round(all_up / all_total * 100, 2) if all_total else None,
                "days": days,
            }
        )

    open_count = sum(1 for p in profiles if p["state"] != ScraperProfile.CircuitState.CLOSED)
    if not profiles or open_count == 0:
        overall = "operational"
    elif open_count == len(profiles):
        overall = "major_outage"
    else:
        overall = "degraded"
    return {"overall": overall, "window_days": DAYS, "profiles": profiles}


class StatusDaySerializer(serializers.Serializer[dict[str, Any]]):
    date = serializers.DateField()
    total = serializers.IntegerField()
    up = serializers.IntegerField()


class StatusProfileSerializer(serializers.Serializer[dict[str, Any]]):
    slug = serializers.CharField()
    competitor = serializers.CharField()
    engine = serializers.CharField()
    state = serializers.CharField()
    uptime_pct = serializers.FloatField(allow_null=True)
    days = StatusDaySerializer(many=True)


class StatusSerializer(serializers.Serializer[dict[str, Any]]):
    overall = serializers.ChoiceField(choices=["operational", "degraded", "major_outage"])
    window_days = serializers.IntegerField()
    profiles = StatusProfileSerializer(many=True)


class PublicStatusView(APIView):
    """Uptime history without URLs, errors or any internal identifiers."""

    authentication_classes = ()
    permission_classes = (AllowAny,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "public"

    @extend_schema(responses=StatusSerializer)
    def get(self, request: Request) -> Response:
        data = cache.get(CACHE_KEY)
        if data is None:
            data = build_status()
            cache.set(CACHE_KEY, data, CACHE_SECONDS)
        return etag_response(request, data)
