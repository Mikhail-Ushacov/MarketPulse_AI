"""Isolated Scrapy runner executed in a fresh subprocess by ScrapyRunner.

WHY: Scrapy's Twisted reactor cannot be restarted inside the same Python process
(`ReactorNotRestartable`) and expects main-thread signal setup, which conflicts
with Huey's `-k thread` consumer on Windows. Subprocess isolation solves both.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import scrapy
from scrapy import signals
from scrapy.crawler import CrawlerProcess
from scrapy.http import Response


class CatalogDiscoverySpider(scrapy.Spider):
    """Paginated category spider extracting SKU cards and product detail links."""

    name = "catalog_discovery"

    def __init__(self, spec: dict[str, Any], *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.spec = spec
        self.start_urls = list(spec["start_urls"])
        self.selectors = spec["discovery_selectors"]

    def parse(self, response: Response) -> Any:
        cards = response.css(self.selectors["item_card"])
        sku_attr = self.selectors.get("sku_attr", "data-sku")

        for card in cards:
            raw_link = card.css(self.selectors["link"]).get()
            if not raw_link:
                continue
            title = (card.css(self.selectors["title"]).get() or "").strip()
            price_raw = (card.css(self.selectors["price"]).get() or "").strip()
            sku = (card.attrib.get(sku_attr, "") or "").strip()
            yield {
                "sku": sku,
                "title": title,
                "url": urljoin(response.url, raw_link),
                "price_raw": price_raw,
            }

        next_sel = self.selectors.get("next_page")
        if next_sel:
            next_href = response.css(next_sel).get()
            if next_href:
                yield response.follow(next_href, callback=self.parse)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
    collected: list[dict[str, Any]] = []

    process = CrawlerProcess(
        settings={
            "LOG_LEVEL": "WARNING",
            "ROBOTSTXT_OBEY": False,
            "USER_AGENT": spec.get("user_agent", "MarketPulseBot/1.0 (+catalog-discovery)"),
            "DOWNLOAD_TIMEOUT": float(spec.get("timeout_seconds", 30.0)),
            "DOWNLOAD_DELAY": float(spec.get("download_delay", 0.0)),
            "RANDOMIZE_DOWNLOAD_DELAY": bool(spec.get("jitter", False)),
            "RETRY_TIMES": int(spec.get("max_retries", 2)),
            "AUTOTHROTTLE_ENABLED": True,
        }
    )

    def _on_item(item: dict[str, Any]) -> None:
        collected.append(dict(item))

    crawler = process.create_crawler(CatalogDiscoverySpider)
    crawler.signals.connect(_on_item, signal=signals.item_scraped)
    process.crawl(crawler, spec=spec)
    process.start()

    Path(args.output).write_text(json.dumps(collected, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
