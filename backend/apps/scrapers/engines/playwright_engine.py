"""Headless Chromium Playwright scraper for JS-rendered SPA pages + visual proofs."""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from apps.scrapers.engines.base import BaseScraper
from apps.scrapers.exceptions import ScraperFetchError, SelectorNotFoundError
from apps.scrapers.parsers import extract_offer_from_html
from apps.scrapers.schemas import ScrapedOffer, ScraperYamlConfig


class PlaywrightScraper(BaseScraper):
    """Browser-backed scraper isolating sync_playwright() per invocation.

    WINDOWS-NOTE: Playwright requires ProactorEventLoop on Windows and must never
    share a Browser/Playwright instance across Huey worker threads.
    """

    def fetch_offer(
        self,
        url: str,
        config: ScraperYamlConfig,
        *,
        media_root: Path | None = None,
    ) -> ScrapedOffer:
        assert config.selectors is not None
        if sys.platform == "win32":
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

        timeout_ms = int(config.timeout_seconds * 1000)
        wait_selector = config.wait_for_selector or config.selectors.price
        screenshot_rel_path = ""
        http_status: int | None = None

        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context(viewport={"width": 1280, "height": 840})
                page = context.new_page()
                try:
                    response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                    http_status = response.status if response is not None else None
                    if http_status is not None and http_status >= 400:
                        raise ScraperFetchError(
                            f"HTTP {http_status} while loading SPA {url}",
                            http_status=http_status,
                        )

                    try:
                        page.wait_for_selector(wait_selector, timeout=timeout_ms)
                        # Also verify price selector specifically after hydration completes
                        page.wait_for_selector(config.selectors.price, timeout=3000)
                    except PlaywrightTimeoutError as exc:
                        broken_shot = self._save_screenshot(page, media_root, prefix="broken")
                        html_excerpt = page.content()[:3000]
                        raise SelectorNotFoundError(
                            f"Timed out waiting for selector '{config.selectors.price}' on {url}",
                            selector_name="price",
                            selector_value=config.selectors.price,
                            url=url,
                            http_status=http_status,
                            dom_snippet=html_excerpt,
                            screenshot_path=broken_shot,
                        ) from exc

                    html = page.content()
                    if config.capture_screenshot:
                        screenshot_rel_path = self._save_screenshot(page, media_root, prefix="snap")
                finally:
                    context.close()
                    browser.close()
        except (SelectorNotFoundError, ScraperFetchError):
            raise
        except PlaywrightError as exc:
            raise ScraperFetchError(f"Playwright failure on {url}: {exc}") from exc

        return extract_offer_from_html(
            html,
            url=url,
            config=config,
            http_status=http_status,
            screenshot_path=screenshot_rel_path,
        )

    @staticmethod
    def _save_screenshot(page: object, media_root: Path | None, *, prefix: str) -> str:
        if media_root is None:
            return ""
        proofs_dir = media_root / "proofs"
        proofs_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{prefix}_{uuid.uuid4().hex[:12]}.png"
        full_path = proofs_dir / filename
        page.screenshot(path=str(full_path), full_page=False)  # type: ignore[attr-defined]
        return f"proofs/{filename}"