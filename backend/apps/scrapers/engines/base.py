"""Abstract Scraper Strategy interface and engine factory."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from apps.scrapers.schemas import ScrapedOffer, ScraperYamlConfig


class BaseScraper(ABC):
    """Strategy contract implemented by single-listing scraping engines."""

    @abstractmethod
    def fetch_offer(
        self,
        url: str,
        config: ScraperYamlConfig,
        *,
        media_root: Path | None = None,
    ) -> ScrapedOffer:
        """Fetch target URL and return normalized ScrapedOffer or raise ScraperError."""


def get_scraper_for_engine(engine: str) -> BaseScraper:
    """Instantiate the scraper strategy matching ScraperProfile.engine."""
    from apps.scrapers.engines.httpx_bs4 import HttpxBs4Scraper
    from apps.scrapers.engines.playwright_engine import PlaywrightScraper

    if engine == "HTTPX_BS4":
        return HttpxBs4Scraper()
    if engine == "PLAYWRIGHT":
        return PlaywrightScraper()
    raise ValueError(f"Single-listing fetch does not support engine '{engine}'.")
