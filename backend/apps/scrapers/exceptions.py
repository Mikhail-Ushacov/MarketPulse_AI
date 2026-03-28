"""Domain exceptions for scraping, selector drift, and config validation."""

from __future__ import annotations

from apps.common.exceptions import DomainError


class ScraperError(Exception):
    """Base exception for all scraper execution failures."""


class InvalidScraperConfigError(ScraperError, DomainError):
    """Raised when a YAML scraper definition fails schema validation."""

    status_code = 400
    code = "INVALID_SCRAPER_CONFIG"
    title = "Invalid scraper configuration"


class ScraperFetchError(ScraperError):
    """Raised on network timeouts, non-200 HTTP responses, or subprocess crashes."""

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status


class SelectorNotFoundError(ScraperError):
    """Raised when a target site changes DOM layout and required CSS selectors break.

    Carries diagnostic context (URL, selector, HTML excerpt, optional screenshot)
    consumed by ScraperOps to create deduplicated GitHub Issues.
    """

    def __init__(
        self,
        message: str,
        *,
        selector_name: str,
        selector_value: str,
        url: str,
        http_status: int | None = None,
        dom_snippet: str = "",
        screenshot_path: str = "",
    ) -> None:
        super().__init__(message)
        self.selector_name = selector_name
        self.selector_value = selector_value
        self.url = url
        self.http_status = http_status
        self.dom_snippet = dom_snippet
        self.screenshot_path = screenshot_path
