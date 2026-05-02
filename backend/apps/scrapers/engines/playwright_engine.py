"""Headless Chromium Playwright scraper for JS-rendered SPA pages + visual proofs."""

from __future__ import annotations

import asyncio
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError

from apps.scrapers.antibot import (
    jitter_pause,
    playwright_context_options,
    playwright_launch_options,
    rate_limiter,
)
from apps.scrapers.engines.base import BaseScraper
from apps.scrapers.exceptions import ScraperFetchError, SelectorNotFoundError
from apps.scrapers.parsers import DOM_SNAPSHOT_LIMIT, extract_offer_from_html
from apps.scrapers.schemas import AntiBotConfig, ScrapedOffer, ScraperYamlConfig


@dataclass
class RenderedPage:
    html: str
    http_status: int | None
    screenshot_path: str = ""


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
        wait_selector = config.wait_for_selector or (
            config.selectors.price if config.selectors else None
        )
        page_result = render_page(
            url,
            anti_bot=config.anti_bot,
            scope=config.competitor_slug,
            timeout_seconds=config.timeout_seconds,
            wait_selector=wait_selector,
            confirm_selector=config.selectors.price if config.selectors else None,
            media_root=media_root,
            capture_screenshot=config.capture_screenshot,
        )
        return extract_offer_from_html(
            page_result.html,
            url=url,
            config=config,
            http_status=page_result.http_status,
            screenshot_path=page_result.screenshot_path,
        )


def render_page(
    url: str,
    *,
    anti_bot: AntiBotConfig,
    scope: str,
    timeout_seconds: float,
    wait_selector: str | None = None,
    confirm_selector: str | None = None,
    media_root: Path | None = None,
    capture_screenshot: bool = False,
    allow_request: Callable[[str], bool] | None = None,
) -> RenderedPage:
    """Load `url` in a fresh headless browser and return the hydrated DOM.

    `allow_request` lets callers (the selector playground) abort sub-requests to hosts
    outside an allow-list.
    """
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    if anti_bot.rate_limit_rpm:
        rate_limiter.acquire(scope, anti_bot.rate_limit_rpm)
    jitter_pause(anti_bot)

    timeout_ms = int(timeout_seconds * 1000)
    screenshot_rel_path = ""
    http_status: int | None = None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(**playwright_launch_options(anti_bot))
            context = browser.new_context(
                viewport={"width": 1280, "height": 840},
                **playwright_context_options(anti_bot),
            )
            page = context.new_page()
            if allow_request is not None:
                _install_request_guard(page, allow_request)
            try:
                response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                http_status = response.status if response is not None else None
                if http_status is not None and http_status >= 400:
                    raise ScraperFetchError(
                        f"HTTP {http_status} while loading {url}",
                        http_status=http_status,
                    )

                if wait_selector:
                    try:
                        page.wait_for_selector(wait_selector, timeout=timeout_ms)
                        if confirm_selector:
                            # Hydration can finish before the price node exists.
                            page.wait_for_selector(confirm_selector, timeout=3000)
                    except PlaywrightTimeoutError as exc:
                        broken_shot = _save_screenshot(page, media_root, prefix="broken")
                        raise SelectorNotFoundError(
                            f"Timed out waiting for selector '{confirm_selector or wait_selector}'"
                            f" on {url}",
                            selector_name="price",
                            selector_value=confirm_selector or wait_selector,
                            url=url,
                            http_status=http_status,
                            dom_snippet=page.content()[:DOM_SNAPSHOT_LIMIT],
                            screenshot_path=broken_shot,
                        ) from exc

                html = page.content()
                if capture_screenshot:
                    screenshot_rel_path = _save_screenshot(page, media_root, prefix="snap")
            finally:
                context.close()
                browser.close()
    except (SelectorNotFoundError, ScraperFetchError):
        raise
    except PlaywrightError as exc:
        raise ScraperFetchError(f"Playwright failure on {url}: {exc}") from exc

    return RenderedPage(html=html, http_status=http_status, screenshot_path=screenshot_rel_path)


def _install_request_guard(page: Page, allow_request: Callable[[str], bool]) -> None:
    def handler(route: Any) -> None:
        if allow_request(route.request.url):
            route.continue_()
        else:
            route.abort()

    page.route("**/*", handler)


def _save_screenshot(page: Page, media_root: Path | None, *, prefix: str) -> str:
    if media_root is None:
        return ""
    proofs_dir = media_root / "proofs"
    proofs_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{prefix}_{uuid.uuid4().hex[:12]}.png"
    page.screenshot(path=str(proofs_dir / filename), full_page=False)
    return f"proofs/{filename}"
