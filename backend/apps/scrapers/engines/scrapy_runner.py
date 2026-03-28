"""Subprocess bridge invoking Scrapy CatalogDiscoverySpider cleanly from Django/Huey."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from django.conf import settings

from apps.scrapers.antibot import pick_user_agent, resolve_proxy
from apps.scrapers.exceptions import ScraperFetchError
from apps.scrapers.parsers import parse_decimal_price
from apps.scrapers.schemas import DiscoveredCatalogItem, ScraperYamlConfig


class ScrapyRunner:
    """Execute Scrapy spiders in an isolated child Python process."""

    def discover_catalog(
        self,
        config: ScraperYamlConfig,
        *,
        start_urls_override: list[str] | None = None,
    ) -> list[DiscoveredCatalogItem]:
        if config.discovery_selectors is None:
            raise ValueError("ScrapyRunner requires discovery_selectors in YAML config.")

        spec: dict[str, Any] = {
            "start_urls": start_urls_override or config.start_urls,
            "timeout_seconds": config.timeout_seconds,
            "discovery_selectors": config.discovery_selectors.model_dump(),
            "user_agent": pick_user_agent(config.anti_bot),
            "max_retries": config.anti_bot.max_retries,
            # Scrapy has its own scheduler, so the RPM cap becomes a per-request delay.
            "download_delay": (
                60.0 / config.anti_bot.rate_limit_rpm if config.anti_bot.rate_limit_rpm else 0.0
            ),
            "jitter": config.anti_bot.jitter_ms[1] > 0,
        }
        proxy = resolve_proxy(config.anti_bot)
        child_env = os.environ.copy()
        if proxy:
            # Scrapy's HttpProxyMiddleware reads the standard proxy variables.
            child_env.update({"http_proxy": proxy, "https_proxy": proxy})

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            in_file = tmp_path / "spider_input.json"
            out_file = tmp_path / "spider_output.json"
            in_file.write_text(json.dumps(spec), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "apps.scrapers.scrapy_project.run_spider",
                    "--input",
                    str(in_file),
                    "--output",
                    str(out_file),
                ],
                cwd=str(settings.BASE_DIR),
                capture_output=True,
                text=True,
                env=child_env,
                timeout=max(int(config.timeout_seconds) + 20, 45),
                check=False,
            )

            if proc.returncode != 0:
                excerpt = (proc.stderr or proc.stdout)[-800:]
                raise ScraperFetchError(
                    f"Scrapy subprocess exited with code {proc.returncode}: {excerpt}"
                )

            raw_items: list[dict[str, Any]] = json.loads(out_file.read_text(encoding="utf-8"))

        results: list[DiscoveredCatalogItem] = []
        for row in raw_items:
            price = parse_decimal_price(str(row.get("price_raw", "")))
            results.append(
                DiscoveredCatalogItem(
                    sku=str(row.get("sku", "")),
                    title=str(row.get("title", "")),
                    url=str(row["url"]),
                    price=price,
                )
            )
        return results
