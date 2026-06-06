"""Operational metrics: scrape latency percentiles, queue depth, circuits and deliveries."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from django.db.models import Count
from huey.contrib.djhuey import HUEY

from apps.catalog.models import PriceSnapshot
from apps.crm.models import PriceIncident
from apps.integrations.models import IntegrationDeliveryLog
from apps.scrapers.models import ScraperProfile, ScrapeRun

WINDOWS: dict[str, timedelta] = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
}
ROW_LIMIT = 20_000
# Runs that never reached the target do not describe how the target performs.
_NOT_MEASURED = (
    ScrapeRun.Status.QUEUED,
    ScrapeRun.Status.RUNNING,
    ScrapeRun.Status.CIRCUIT_OPEN,
)


def percentile(values: list[float], pct: float) -> float | None:
    """Linear-interpolated percentile (the same definition as numpy's default)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct / 100
    low, high = math.floor(rank), math.ceil(rank)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def _summarise(durations: list[float], total: int, successes: int) -> dict[str, Any]:
    def rounded(value: float | None) -> int | None:
        return None if value is None else round(value)

    return {
        "runs": total,
        "success_rate": round(successes / total, 4) if total else None,
        "p50_ms": rounded(percentile(durations, 50)),
        "p95_ms": rounded(percentile(durations, 95)),
        "p99_ms": rounded(percentile(durations, 99)),
    }


def scrape_latency(now: datetime) -> dict[str, Any]:
    """Per-window latency summary overall, by engine and by profile."""
    report: dict[str, Any] = {}
    for label, span in WINDOWS.items():
        rows = (
            ScrapeRun.objects.filter(created_at__gte=now - span)
            .exclude(status__in=_NOT_MEASURED)
            .values_list("profile__slug", "profile__engine", "status", "duration_ms")[:ROW_LIMIT]
        )
        buckets: dict[tuple[str, str], list[tuple[str, int | None]]] = defaultdict(list)
        for slug, engine, status, duration in rows:
            buckets[("engine", engine)].append((status, duration))
            buckets[("profile", slug)].append((status, duration))
            buckets[("all", "all")].append((status, duration))

        def build(items: list[tuple[str, int | None]]) -> dict[str, Any]:
            ok = sum(1 for status, _ in items if status in {"SUCCESS", "QUARANTINED"})
            durations = [float(d) for _, d in items if d is not None]
            return _summarise(durations, len(items), ok)

        report[label] = {
            "overall": build(buckets.get(("all", "all"), [])),
            "by_engine": {k[1]: build(v) for k, v in buckets.items() if k[0] == "engine"},
            "by_profile": {k[1]: build(v) for k, v in buckets.items() if k[0] == "profile"},
        }
    return report


def queue_depth() -> dict[str, int]:
    return {
        "pending": HUEY.pending_count(),
        "scheduled": HUEY.scheduled_count(),
    }


def circuits() -> list[dict[str, Any]]:
    return [
        {
            "profile": profile.slug,
            "state": profile.circuit_state,
            "consecutive_failures": profile.consecutive_failures,
            "opened_at": profile.circuit_opened_at,
        }
        for profile in ScraperProfile.objects.order_by("slug")
    ]


def deliveries(now: datetime) -> dict[str, Any]:
    since = now - timedelta(hours=24)
    rows = IntegrationDeliveryLog.objects.filter(created_at__gte=since).values_list(
        "provider", "status", "latency_ms"
    )[:ROW_LIMIT]
    grouped: dict[str, list[tuple[str, int | None]]] = defaultdict(list)
    for provider, status, latency in rows:
        grouped[provider].append((status, latency))
    report: dict[str, Any] = {}
    for provider, items in sorted(grouped.items()):
        failed = sum(1 for status, _ in items if status == "FAILED")
        latencies = [float(lat) for _, lat in items if lat is not None]
        p95 = percentile(latencies, 95)
        report[provider] = {
            "total": len(items),
            "failed": failed,
            "success_rate": round((len(items) - failed) / len(items), 4),
            "p95_ms": None if p95 is None else round(p95),
        }
    return report


def health_heatmap(now: datetime, hours: int = 24) -> list[dict[str, Any]]:
    """Per profile, one cell per hour: runs and how many of them succeeded."""
    start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours - 1)
    rows = (
        ScrapeRun.objects.filter(created_at__gte=start)
        .exclude(status__in=_NOT_MEASURED)
        .values_list("profile__slug", "created_at", "status")[:ROW_LIMIT]
    )
    grid: dict[str, list[list[int]]] = {
        slug: [[0, 0] for _ in range(hours)]
        for slug in ScraperProfile.objects.order_by("slug").values_list("slug", flat=True)
    }
    for slug, created_at, status in rows:
        index = int((created_at - start).total_seconds() // 3600)
        if slug in grid and 0 <= index < hours:
            grid[slug][index][0] += 1
            grid[slug][index][1] += status in {"SUCCESS", "QUARANTINED"}
    return [
        {"profile": slug, "cells": [{"runs": r, "ok": ok} for r, ok in cells]}
        for slug, cells in grid.items()
    ]


def daily_counts(now: datetime, days: int = 14) -> dict[str, list[int]]:
    """Sparkline series for the overview cards, oldest day first."""
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)

    def series(created: Any) -> list[int]:
        counts = [0] * days
        for moment in created:
            index = (moment - start).days
            if 0 <= index < days:
                counts[index] += 1
        return counts

    return {
        "incidents": series(
            PriceIncident.objects.filter(created_at__gte=start).values_list("created_at", flat=True)
        ),
        "runs": series(
            ScrapeRun.objects.filter(created_at__gte=start).values_list("created_at", flat=True)[
                :ROW_LIMIT
            ]
        ),
    }


def build_metrics(now: datetime) -> dict[str, Any]:
    open_incidents = {
        row["severity"]: row["n"]
        for row in PriceIncident.objects.filter(
            status__in=(PriceIncident.Status.NEW, PriceIncident.Status.INVESTIGATING)
        )
        .values("severity")
        .annotate(n=Count("id"))
    }
    return {
        "generated_at": now,
        "scrapes": scrape_latency(now),
        "queue": queue_depth(),
        "circuits": circuits(),
        "deliveries": deliveries(now),
        "quarantine_pending": PriceSnapshot.objects.filter(
            quarantine_state=PriceSnapshot.QuarantineState.PENDING
        ).count(),
        "open_incidents": open_incidents,
        "heatmap": health_heatmap(now),
        "trends": daily_counts(now),
    }
