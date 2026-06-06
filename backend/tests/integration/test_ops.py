"""Metrics, Prometheus exposition and the public status page."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing
from apps.ops.metrics import percentile
from apps.scrapers.models import ScraperProfile, ScrapeRun

pytestmark = pytest.mark.django_db


def test_percentile_interpolates_like_numpy() -> None:
    values = [10.0, 20.0, 30.0, 40.0]
    assert percentile(values, 50) == 25.0
    assert percentile(values, 95) == pytest.approx(38.5)
    assert percentile([7.0], 99) == 7.0
    assert percentile([], 50) is None


def _runs(listing: CompetitorListing, specs: list[tuple[str, int, timedelta]]) -> None:
    now = timezone.now()
    for status, duration, age in specs:
        run = ScrapeRun.objects.create(
            profile=listing.scraper_profile, listing=listing, status=status, duration_ms=duration
        )
        ScrapeRun.objects.filter(pk=run.pk).update(created_at=now - age)


def test_metrics_report_latency_windows_queue_and_circuits(
    api_client: APIClient, operator_user: User, listing: CompetitorListing
) -> None:
    _runs(
        listing,
        [
            ("SUCCESS", 100, timedelta(minutes=5)),
            ("SUCCESS", 300, timedelta(minutes=10)),
            ("FAILED", 900, timedelta(minutes=20)),
            ("SUCCESS", 200, timedelta(hours=5)),
            ("CIRCUIT_OPEN", 0, timedelta(minutes=1)),  # never reached the target
        ],
    )
    ScraperProfile.objects.update(circuit_state="OPEN", consecutive_failures=5)
    api_client.force_authenticate(user=operator_user)

    body = api_client.get(reverse("ops-metrics")).json()

    hour = body["scrapes"]["1h"]["overall"]
    assert hour["runs"] == 3
    assert hour["success_rate"] == pytest.approx(0.6667, abs=1e-4)
    assert hour["p50_ms"] == 300
    assert body["scrapes"]["24h"]["overall"]["runs"] == 4
    assert body["scrapes"]["1h"]["by_engine"]["HTTPX_BS4"]["runs"] == 3
    assert body["circuits"][0]["state"] == "OPEN"
    assert set(body["queue"]) == {"pending", "scheduled"}


def test_metrics_are_conditional_and_restricted(api_client: APIClient, operator_user: User) -> None:
    assert api_client.get(reverse("ops-metrics")).status_code == 401
    api_client.force_authenticate(user=operator_user)
    first = api_client.get(reverse("ops-metrics"))
    again = api_client.get(reverse("ops-metrics"), HTTP_IF_NONE_MATCH=first["ETag"])
    assert again.status_code == 304


def test_prometheus_endpoint_needs_a_token(
    client: Any, settings: Any, listing: CompetitorListing
) -> None:
    settings.DEBUG = False
    settings.METRICS_TOKEN = ""
    assert client.get("/metrics").status_code == 404

    settings.METRICS_TOKEN = "s3cret"
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", HTTP_AUTHORIZATION="Bearer wrong").status_code == 401

    ok = client.get("/metrics", HTTP_AUTHORIZATION="Bearer s3cret")
    assert ok.status_code == 200
    text = ok.content.decode()
    assert "marketpulse_queue_tasks" in text
    assert 'marketpulse_circuit_state{profile="fake-shop-profile"} 0.0' in text


def test_public_status_exposes_uptime_but_no_internals(
    client: Any, listing: CompetitorListing
) -> None:
    _runs(
        listing,
        [
            ("SUCCESS", 100, timedelta(hours=1)),
            ("SUCCESS", 100, timedelta(hours=2)),
            ("FAILED", 100, timedelta(hours=3)),
            ("QUEUED", 0, timedelta(minutes=1)),
        ],
    )
    res = client.get(reverse("public-status"))
    assert res.status_code == 200
    body = res.json()

    assert body["overall"] == "operational"
    profile = body["profiles"][0]
    assert profile["competitor"] == "Fake-Shop"
    assert profile["uptime_pct"] == pytest.approx(66.67, abs=0.01)
    assert len(profile["days"]) == 30
    assert "url" not in str(body).lower()

    ScraperProfile.objects.update(circuit_state="OPEN")
    from django.core.cache import cache

    cache.clear()
    assert client.get(reverse("public-status")).json()["overall"] == "major_outage"


def test_public_status_ignores_a_malformed_api_key(client: Any, listing: CompetitorListing) -> None:
    assert client.get(reverse("public-status"), HTTP_X_API_KEY="garbage").status_code == 200


def test_heatmap_and_daily_trends_cover_the_recent_window(listing: CompetitorListing) -> None:
    from apps.ops.metrics import daily_counts, health_heatmap

    now = timezone.now()
    ScrapeRun.objects.create(profile=listing.scraper_profile, status="SUCCESS")
    ScrapeRun.objects.create(profile=listing.scraper_profile, status="FAILED")

    (row,) = health_heatmap(now)
    assert len(row["cells"]) == 24 and row["cells"][-1] == {"runs": 2, "ok": 1}
    assert daily_counts(now)["runs"][-1] == 2 and len(daily_counts(now)["incidents"]) == 14
