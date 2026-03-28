"""Scrape orchestration: circuit breaker, price quarantine, promotions and visual drift."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.utils import timezone
from PIL import Image, ImageDraw

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product
from apps.crm.models import PriceIncident
from apps.scrapers import services
from apps.scrapers.exceptions import ScraperFetchError, SelectorNotFoundError
from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.schemas import ScrapedOffer
from apps.scrapers.visual import DRIFT_THRESHOLD, dhash, hamming

pytestmark = pytest.mark.django_db

PROFILE_YAML = """
slug: fake-profile
competitor_slug: fake-shop
engine: HTTPX_BS4
price_source: jsonld
circuit_breaker:
  failure_threshold: 3
  cooldown_seconds: 60
"""


class ScriptedScraper:
    """Returns queued offers, raising any queued exception instead."""

    def __init__(self) -> None:
        self.queue: list[ScrapedOffer | Exception] = []
        self.calls = 0

    def fetch_offer(self, url: str, config: Any, *, media_root: Path | None = None) -> ScrapedOffer:
        self.calls += 1
        item = self.queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def scraper(monkeypatch: pytest.MonkeyPatch) -> ScriptedScraper:
    fake = ScriptedScraper()
    monkeypatch.setattr(services, "get_scraper_for_engine", lambda engine: fake)
    return fake


@pytest.fixture
def listing() -> CompetitorListing:
    competitor = Competitor.objects.create(name="Fake", slug="fake-shop", base_url="http://x")
    profile = ScraperProfile.objects.create(
        slug="fake-profile",
        competitor=competitor,
        engine="HTTPX_BS4",
        config_yaml=PROFILE_YAML,
        config_hash="0" * 64,
    )
    product = Product.objects.create(
        sku="SKU-1",
        title="Thing",
        category="Misc",
        our_price=Decimal("4490.00"),
        cost_price=Decimal("3000.00"),
    )
    return CompetitorListing.objects.create(
        product=product,
        competitor=competitor,
        scraper_profile=profile,
        url="http://x/p/1",
        last_price=Decimal("4500.00"),
        last_in_stock=True,
    )


def _offer(price: str, *, old: str | None = None, in_stock: bool = True) -> ScrapedOffer:
    return ScrapedOffer(
        price=Decimal(price),
        old_price=Decimal(old) if old else None,
        in_stock=in_stock,
    )


def _seed_history(listing: CompetitorListing, price: str = "4500.00", days: int = 12) -> None:
    now = timezone.now()
    PriceSnapshot.objects.bulk_create(
        PriceSnapshot(
            listing=listing,
            price=Decimal(price) + Decimal(day % 3) * 10,
            scraped_at=now - timedelta(days=day),
        )
        for day in range(1, days + 1)
    )


def test_circuit_opens_skips_runs_and_recovers_through_a_probe(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    profile = listing.scraper_profile
    scraper.queue = [ScraperFetchError("boom")] * 3

    statuses = [services.execute_listing_scrape(str(listing.id)).status for _ in range(3)]
    assert statuses == [ScrapeRun.Status.FAILED] * 3
    profile.refresh_from_db()
    assert profile.circuit_state == ScraperProfile.CircuitState.OPEN

    skipped = services.execute_listing_scrape(str(listing.id))
    assert skipped.status == ScrapeRun.Status.CIRCUIT_OPEN
    assert scraper.calls == 3  # the open circuit never reached the scraper

    ScraperProfile.objects.filter(pk=profile.pk).update(
        circuit_opened_at=timezone.now() - timedelta(seconds=120)
    )
    scraper.queue = [ScraperFetchError("still down")]
    probe = services.execute_listing_scrape(str(listing.id))
    assert probe.status == ScrapeRun.Status.FAILED
    profile.refresh_from_db()
    assert profile.circuit_state == ScraperProfile.CircuitState.OPEN  # failed probe re-opens

    ScraperProfile.objects.filter(pk=profile.pk).update(
        circuit_opened_at=timezone.now() - timedelta(seconds=120)
    )
    scraper.queue = [_offer("4500.00")]
    recovered = services.execute_listing_scrape(str(listing.id))
    assert recovered.status == ScrapeRun.Status.SUCCESS
    profile.refresh_from_db()
    assert profile.circuit_state == ScraperProfile.CircuitState.CLOSED
    assert profile.consecutive_failures == 0


def test_only_one_caller_wins_the_half_open_probe(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    from apps.scrapers import circuit
    from apps.scrapers.schemas import CircuitBreakerConfig

    profile = listing.scraper_profile
    ScraperProfile.objects.filter(pk=profile.pk).update(
        circuit_state=ScraperProfile.CircuitState.OPEN,
        circuit_opened_at=timezone.now() - timedelta(seconds=300),
    )
    config = CircuitBreakerConfig(cooldown_seconds=60)
    first = ScraperProfile.objects.get(pk=profile.pk)
    second = ScraperProfile.objects.get(pk=profile.pk)

    circuit.before_call(first, config)  # claims the probe
    with pytest.raises(circuit.CircuitOpenError):
        circuit.before_call(second, config)  # sees HALF_OPEN with a fresh timestamp


def test_selector_failures_also_count_toward_the_breaker(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    broken = SelectorNotFoundError("gone", selector_name="price", selector_value=".p", url="u")
    scraper.queue = [broken] * 3
    for _ in range(3):
        services.execute_listing_scrape(str(listing.id))
    listing.scraper_profile.refresh_from_db()
    assert listing.scraper_profile.circuit_state == ScraperProfile.CircuitState.OPEN


def test_absurd_price_is_quarantined_instead_of_raising_incidents(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    _seed_history(listing)
    scraper.queue = [_offer("45.00")]  # a decimal point lost in parsing

    run = services.execute_listing_scrape(str(listing.id))

    assert run.status == ScrapeRun.Status.QUARANTINED
    snapshot = PriceSnapshot.objects.get(scrape_run=run)
    assert snapshot.quarantine_state == PriceSnapshot.QuarantineState.PENDING
    listing.refresh_from_db()
    assert listing.last_price == Decimal("4500.00")
    assert not PriceIncident.objects.exists()

    # Quarantined values must not poison the baseline for the next scrape.
    scraper.queue = [_offer("4480.00")]
    assert services.execute_listing_scrape(str(listing.id)).status == ScrapeRun.Status.SUCCESS


def test_real_promotions_are_not_quarantined(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    _seed_history(listing)
    scraper.queue = [_offer("3900.00")]  # -13%: a big drop, but plausible
    assert services.execute_listing_scrape(str(listing.id)).status == ScrapeRun.Status.SUCCESS


def test_promo_without_undercut_opens_a_single_promo_incident(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    scraper.queue = [
        _offer("4600.00", old="5200.00"),
        _offer("4600.00", old="5200.00"),
        _offer("4600.00"),
    ]
    services.execute_listing_scrape(str(listing.id))
    services.execute_listing_scrape(str(listing.id))

    promos = PriceIncident.objects.filter(incident_type=PriceIncident.IncidentType.PROMO_STARTED)
    assert promos.count() == 1
    assert "-11.54%" in promos.get().title

    services.execute_listing_scrape(str(listing.id))
    assert promos.get().notes.filter(body__startswith="Promotion ended").exists()


def test_undercutting_promo_raises_the_price_incident_only(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    scraper.queue = [_offer("3900.00", old="4500.00")]
    services.execute_listing_scrape(str(listing.id))
    kinds = set(PriceIncident.objects.values_list("incident_type", flat=True))
    assert kinds == {PriceIncident.IncidentType.PRICE_DROP}


def _page(path: Path, *, banner: bool) -> Path:
    image = Image.new("RGB", (640, 420), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((40, 60, 600, 120), fill=(30, 30, 30))
    draw.rectangle((40, 160, 300, 380), fill=(200, 200, 205))
    if banner:
        draw.rectangle((0, 0, 640, 50), fill=(245, 158, 11))
        draw.rectangle((320, 160, 600, 380), fill=(15, 23, 42))
    image.save(path)
    return path


def test_perceptual_hash_separates_a_redesign_from_a_text_tweak(tmp_path: Path) -> None:
    base = _page(tmp_path / "a.png", banner=False)
    same = _page(tmp_path / "b.png", banner=False)
    redesigned = _page(tmp_path / "c.png", banner=True)

    assert hamming(dhash(base), dhash(same)) == 0
    assert hamming(dhash(base), dhash(redesigned)) >= DRIFT_THRESHOLD


def test_layout_drift_raises_an_early_warning_incident(
    listing: CompetitorListing,
    scraper: ScriptedScraper,
    settings: Any,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    (tmp_path / "proofs").mkdir()
    _page(tmp_path / "proofs" / "one.png", banner=False)
    _page(tmp_path / "proofs" / "two.png", banner=True)

    first = _offer("4500.00")
    first.screenshot_path = "proofs/one.png"
    second = _offer("4500.00")
    second.screenshot_path = "proofs/two.png"
    scraper.queue = [first, second]

    run_one = services.execute_listing_scrape(str(listing.id))
    assert run_one.visual_hash and run_one.visual_distance is None
    assert not PriceIncident.objects.exists()

    run_two = services.execute_listing_scrape(str(listing.id))
    assert run_two.visual_distance is not None
    assert run_two.visual_distance >= DRIFT_THRESHOLD
    drift = PriceIncident.objects.get()
    assert drift.incident_type == PriceIncident.IncidentType.LAYOUT_DRIFT
    assert drift.severity == PriceIncident.Severity.LOW


def test_quarantine_review_endpoints(
    listing: CompetitorListing, scraper: ScriptedScraper, operator_user: Any
) -> None:
    from django.urls import reverse
    from rest_framework.test import APIClient

    _seed_history(listing)
    scraper.queue = [_offer("45.00"), _offer("40.00")]
    services.execute_listing_scrape(str(listing.id))
    services.execute_listing_scrape(str(listing.id))
    first, second = PriceSnapshot.objects.filter(quarantine_state="PENDING").order_by("scraped_at")

    client = APIClient()
    client.force_authenticate(user=operator_user)

    rejected = client.post(reverse("snapshot-reject", kwargs={"pk": str(first.pk)}))
    assert rejected.status_code == 200
    assert rejected.json()["quarantine_state"] == "REJECTED"
    listing.refresh_from_db()
    assert listing.last_price == Decimal("4500.00")

    again = client.post(reverse("snapshot-reject", kwargs={"pk": str(first.pk)}))
    assert again.status_code == 409
    assert again.json()["code"] == "NOT_QUARANTINED"

    accepted = client.post(reverse("snapshot-accept", kwargs={"pk": str(second.pk)}))
    assert accepted.status_code == 200
    listing.refresh_from_db()
    assert listing.last_price == Decimal("40.00")
    assert PriceIncident.objects.filter(
        incident_type=PriceIncident.IncidentType.PRICE_DROP
    ).exists()


def test_scheduler_runs_only_profiles_whose_cron_fired(
    listing: CompetitorListing, scraper: ScriptedScraper
) -> None:
    from apps.scrapers.tasks import enqueue_due_profiles

    profile = listing.scraper_profile
    now = timezone.now()
    ScraperProfile.objects.filter(pk=profile.pk).update(
        schedule_cron="0 * * * *", last_scheduled_at=now - timedelta(minutes=5)
    )
    scraper.queue = [_offer("4500.00")] * 3

    # Last dispatched five minutes ago and the cron is hourly: nothing is due, unless the
    # top of the hour fell inside that window.
    due_now = enqueue_due_profiles(now)
    crossed_the_hour = (now - timedelta(minutes=5)).hour != now.hour
    assert due_now == (1 if crossed_the_hour else 0)

    ScraperProfile.objects.filter(pk=profile.pk).update(last_scheduled_at=now - timedelta(hours=2))
    assert enqueue_due_profiles(now) == 1
    # The slot is claimed, so a second scheduler tick in the same minute does nothing.
    assert enqueue_due_profiles(now) == 0
