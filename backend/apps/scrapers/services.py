"""Orchestration services for YAML GitOps sync, scrape runs, and catalog discovery."""

from __future__ import annotations

import hashlib
import time
import uuid
from functools import partial
from pathlib import Path

import yaml
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from pydantic import ValidationError

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product
from apps.crm.services import (
    create_selector_broken_incident,
    evaluate_snapshot_for_incidents,
)
from apps.integrations.tasks import dispatch_github_scraperops_task
from apps.scrapers.engines.base import get_scraper_for_engine
from apps.scrapers.engines.scrapy_runner import ScrapyRunner
from apps.scrapers.exceptions import (
    InvalidScraperConfigError,
    ScraperFetchError,
    SelectorNotFoundError,
)
from apps.scrapers.models import ScraperProfile, ScrapeRun
from apps.scrapers.schemas import DiscoveredCatalogItem, ScraperYamlConfig


def parse_and_validate_yaml(raw_yaml: str) -> tuple[ScraperYamlConfig, str]:
    """Parse raw YAML text, validate via Pydantic, and compute SHA-256 hash."""
    try:
        loaded = yaml.safe_load(raw_yaml)
    except yaml.YAMLError as exc:
        raise InvalidScraperConfigError(f"Malformed YAML syntax: {exc}") from exc

    if not isinstance(loaded, dict):
        raise InvalidScraperConfigError("YAML root must be a key-value mapping.")

    try:
        parsed = ScraperYamlConfig.model_validate(loaded)
    except ValidationError as exc:
        raise InvalidScraperConfigError(f"Invalid scraper schema: {exc}") from exc

    digest = hashlib.sha256(raw_yaml.encode("utf-8")).hexdigest()
    return parsed, digest


def sync_yaml_configs_from_disk(configs_dir: Path | None = None) -> list[ScraperProfile]:
    """Upsert ScraperProfile rows from `configs/scrapers/*.yaml` on disk."""
    directory = configs_dir or Path(settings.SCRAPER_CONFIGS_DIR)
    if not directory.exists():
        return []

    synced: list[ScraperProfile] = []
    for yaml_file in sorted(directory.glob("*.yaml")):
        raw_yaml = yaml_file.read_text(encoding="utf-8")
        sandbox_url = str(getattr(settings, "SANDBOX_BASE_URL", "http://127.0.0.1:8000"))
        effective_yaml = raw_yaml.replace("http://127.0.0.1:8000", sandbox_url)

        parsed, digest = parse_and_validate_yaml(effective_yaml)
        competitor, _ = Competitor.objects.get_or_create(
            slug=parsed.competitor_slug,
            defaults={
                "name": parsed.competitor_name or parsed.competitor_slug.capitalize(),
                "base_url": sandbox_url,
            },
        )
        profile, _ = ScraperProfile.objects.update_or_create(
            slug=parsed.slug,
            defaults={
                "competitor": competitor,
                "engine": parsed.engine,
                "yaml_path": f"configs/scrapers/{yaml_file.name}",
                "config_yaml": effective_yaml,
                "config_hash": digest,
                "schedule_cron": parsed.schedule_cron,
            },
        )
        synced.append(profile)
    return synced


def _save_dom_snippet(html: str, media_root: Path) -> str:
    snippets_dir = media_root / "dom_snippets"
    snippets_dir.mkdir(parents=True, exist_ok=True)
    filename = f"dom_{uuid.uuid4().hex[:12]}.html"
    (snippets_dir / filename).write_text(html, encoding="utf-8")
    return f"dom_snippets/{filename}"


def execute_listing_scrape(
    listing_id: str,
    *,
    run_id: str | None = None,
    triggered_by: str = ScrapeRun.TriggeredBy.USER,
) -> ScrapeRun:
    """Run single-listing scrape, persist PriceSnapshot, and trigger CRM evaluation."""
    listing = CompetitorListing.objects.select_related(
        "product",
        "competitor",
        "scraper_profile",
    ).get(id=listing_id)
    profile = listing.scraper_profile

    if run_id is not None:
        run = ScrapeRun.objects.get(id=run_id)
    else:
        run = ScrapeRun.objects.create(
            profile=profile,
            listing=listing,
            triggered_by=triggered_by,
            status=ScrapeRun.Status.QUEUED,
        )

    run.status = ScrapeRun.Status.RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_at", "updated_at"])

    started = time.perf_counter()
    media_root = Path(settings.MEDIA_ROOT)

    try:
        config, _ = parse_and_validate_yaml(profile.config_yaml)
        scraper = get_scraper_for_engine(profile.engine)
        offer = scraper.fetch_offer(listing.url, config, media_root=media_root)

        prev_price = listing.last_price
        prev_stock = listing.last_in_stock

        with transaction.atomic():
            snapshot = PriceSnapshot.objects.create(
                listing=listing,
                scrape_run=run,
                price=offer.price,
                in_stock=offer.in_stock,
                rating=offer.rating,
                reviews_count=offer.reviews_count,
                raw_reviews_sample=offer.reviews_sample,
                screenshot_path=offer.screenshot_path,
            )
            listing.last_price = offer.price
            listing.last_in_stock = offer.in_stock
            listing.last_checked_at = timezone.now()
            listing.save(
                update_fields=["last_price", "last_in_stock", "last_checked_at", "updated_at"]
            )

            run.status = ScrapeRun.Status.SUCCESS
            run.items_scraped = 1
            run.screenshot_path = offer.screenshot_path

            evaluate_snapshot_for_incidents(
                snapshot,
                previous_price=prev_price,
                previous_in_stock=prev_stock,
            )

    except SelectorNotFoundError as exc:
        dom_rel = _save_dom_snippet(exc.dom_snippet, media_root) if exc.dom_snippet else ""
        run.status = ScrapeRun.Status.SELECTOR_BROKEN
        run.error_type = "SelectorNotFoundError"
        run.error_message = str(exc)
        run.dom_snippet_path = dom_rel
        run.screenshot_path = exc.screenshot_path
        create_selector_broken_incident(
            listing=listing,
            run=run,
            error_message=str(exc),
        )
        transaction.on_commit(
            partial(
                dispatch_github_scraperops_task,
                str(run.id),
                exc.selector_name,
                exc.selector_value,
                exc.dom_snippet,
            )
        )

    except (ScraperFetchError, InvalidScraperConfigError, ValueError) as exc:
        run.status = ScrapeRun.Status.FAILED
        run.error_type = type(exc).__name__
        run.error_message = str(exc)

    finally:
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        run.finished_at = timezone.now()
        run.save()

    return run


def execute_discovery_scrape(
    profile_id: str,
    *,
    run_id: str | None = None,
    start_urls_override: list[str] | None = None,
    triggered_by: str = ScrapeRun.TriggeredBy.USER,
) -> tuple[ScrapeRun, list[DiscoveredCatalogItem]]:
    """Run Scrapy spider in subprocess and auto-link discovered SKUs to catalog Products."""
    profile = ScraperProfile.objects.select_related("competitor").get(id=profile_id)
    if run_id is not None:
        run = ScrapeRun.objects.get(id=run_id)
    else:
        run = ScrapeRun.objects.create(
            profile=profile,
            triggered_by=triggered_by,
            status=ScrapeRun.Status.QUEUED,
        )

    run.status = ScrapeRun.Status.RUNNING
    run.started_at = timezone.now()
    run.save(update_fields=["status", "started_at", "updated_at"])

    started = time.perf_counter()
    discovered: list[DiscoveredCatalogItem] = []

    try:
        config, _ = parse_and_validate_yaml(profile.config_yaml)
        runner = ScrapyRunner()
        discovered = runner.discover_catalog(config, start_urls_override=start_urls_override)

        fallback_profile = (
            ScraperProfile.objects.filter(
                competitor=profile.competitor,
                engine__in=[ScraperProfile.Engine.HTTPX_BS4, ScraperProfile.Engine.PLAYWRIGHT],
                is_enabled=True,
            ).first()
            or profile
        )

        with transaction.atomic():
            for item in discovered:
                if not item.sku:
                    continue
                product = Product.objects.filter(sku=item.sku).first()
                if product is None:
                    continue
                CompetitorListing.objects.get_or_create(
                    product=product,
                    competitor=profile.competitor,
                    url=item.url,
                    defaults={
                        "scraper_profile": fallback_profile,
                        "external_id": item.sku,
                        "last_price": item.price,
                    },
                )

        run.status = ScrapeRun.Status.SUCCESS
        run.items_scraped = len(discovered)

    except (ScraperFetchError, InvalidScraperConfigError, ValueError) as exc:
        run.status = ScrapeRun.Status.FAILED
        run.error_type = type(exc).__name__
        run.error_message = str(exc)

    finally:
        run.duration_ms = int((time.perf_counter() - started) * 1000)
        run.finished_at = timezone.now()
        run.save()

    return run, discovered