"""Lightweight HTTPX + BeautifulSoup4 scraper for SSR e-commerce pages."""

from __future__ import annotations

from pathlib import Path

import httpx

from apps.scrapers.antibot import pick_user_agent, polite_get, resolve_proxy
from apps.scrapers.engines.base import BaseScraper
from apps.scrapers.exceptions import ScraperFetchError
from apps.scrapers.parsers import extract_offer_from_html
from apps.scrapers.schemas import ScrapedOffer, ScraperYamlConfig


class HttpxBs4Scraper(BaseScraper):
    """Fast static HTML scraper using httpx connection timeouts and lxml parser."""

    def fetch_offer(
        self,
        url: str,
        config: ScraperYamlConfig,
        *,
        media_root: Path | None = None,
    ) -> ScrapedOffer:
        headers = {
            "User-Agent": pick_user_agent(config.anti_bot),
            "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7",
        }
        try:
            with httpx.Client(
                timeout=config.timeout_seconds,
                follow_redirects=True,
                headers=headers,
                proxy=resolve_proxy(config.anti_bot),
            ) as client:
                response = polite_get(
                    client, url, scope=config.competitor_slug, config=config.anti_bot
                )
                response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ScraperFetchError(
                f"HTTP {exc.response.status_code} while fetching {url}",
                http_status=exc.response.status_code,
            ) from exc

        return extract_offer_from_html(
            response.text,
            url=url,
            config=config,
            http_status=response.status_code,
        )
