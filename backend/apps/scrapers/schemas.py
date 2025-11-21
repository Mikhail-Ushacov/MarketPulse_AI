"""Pydantic v2 contracts for YAML scraper profiles and extracted offers."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SelectorMap(BaseModel):
    """CSS selectors used by HTTPX+BS4 and Playwright product scrapers."""

    price: str = Field(min_length=1)
    stock: str = Field(min_length=1)
    out_of_stock_keyword: str = "out of stock"
    rating: str | None = None
    review_item: str | None = None
    review_author: str | None = None
    review_score: str | None = None
    review_text: str | None = None


class CatalogDiscoverySelectors(BaseModel):
    """Scrapy CSS/attr selectors used for bulk category discovery spiders."""

    item_card: str = Field(min_length=1)
    title: str = Field(min_length=1)
    link: str = Field(min_length=1)
    price: str = Field(min_length=1)
    sku_attr: str = "data-sku"
    next_page: str | None = None


class ScraperYamlConfig(BaseModel):
    """Validated representation of `configs/scrapers/*.yaml`."""

    slug: str = Field(min_length=2, max_length=80)
    competitor_slug: str = Field(min_length=2, max_length=80)
    engine: Literal["HTTPX_BS4", "PLAYWRIGHT", "SCRAPY"]
    schedule_cron: str = "0 */6 * * *"
    timeout_seconds: float = Field(default=15.0, ge=1.0, le=120.0)
    wait_for_selector: str | None = None
    capture_screenshot: bool = False
    start_urls: list[str] = Field(default_factory=list)
    selectors: SelectorMap | None = None
    discovery_selectors: CatalogDiscoverySelectors | None = None

    @model_validator(mode="after")
    def validate_engine_requirements(self) -> ScraperYamlConfig:
        if self.engine in {"HTTPX_BS4", "PLAYWRIGHT"} and self.selectors is None:
            raise ValueError(f"Engine {self.engine} requires a 'selectors' mapping.")
        if self.engine == "SCRAPY":
            if self.discovery_selectors is None:
                raise ValueError("Engine SCRAPY requires 'discovery_selectors'.")
            if not self.start_urls:
                raise ValueError("Engine SCRAPY requires at least one entry in 'start_urls'.")
        return self


class ScrapedOffer(BaseModel):
    """Normalized product snapshot returned by single-item scraper engines."""

    price: Decimal
    in_stock: bool
    rating: Decimal | None = None
    reviews_count: int = 0
    reviews_sample: list[dict[str, Any]] = Field(default_factory=list)
    screenshot_path: str = ""


class DiscoveredCatalogItem(BaseModel):
    """Product lead discovered by Scrapy bulk category spider."""

    sku: str = ""
    title: str
    url: str
    price: Decimal | None = None