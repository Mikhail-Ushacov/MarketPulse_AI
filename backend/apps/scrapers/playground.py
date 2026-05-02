"""Try CSS selectors against a live page or pasted HTML without saving anything."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag

from apps.scrapers.antibot import DEFAULT_USER_AGENT
from apps.scrapers.engines.playwright_engine import render_page
from apps.scrapers.exceptions import ScraperError, SelectorNotFoundError
from apps.scrapers.netguard import assert_url_allowed, is_request_allowed
from apps.scrapers.parsers import (
    extract_offer_from_html,
    extract_offer_from_jsonld,
    parse_decimal_price,
)
from apps.scrapers.schemas import AntiBotConfig, ScraperYamlConfig, SelectorMap

MAX_BODY_BYTES = 2_000_000
SAMPLE_LIMIT = 5
TEXT_LIMIT = 200
MARKUP_LIMIT = 400


@dataclass
class PlaygroundRequest:
    selectors: dict[str, str]
    engine: str = "HTTPX_BS4"
    price_source: str = "css"
    url: str | None = None
    html: str | None = None
    timeout_seconds: float = 12.0
    wait_for_selector: str | None = None


@dataclass
class PlaygroundResult:
    origin: str
    http_status: int | None
    html_bytes: int
    timings_ms: dict[str, int]
    results: list[dict[str, Any]] = field(default_factory=list)
    offer: dict[str, Any] | None = None
    offer_error: str = ""


def _fetch(request: PlaygroundRequest) -> tuple[str, int | None]:
    assert request.url is not None
    assert_url_allowed(request.url)

    if request.engine == "PLAYWRIGHT":
        page = render_page(
            request.url,
            anti_bot=AntiBotConfig(),
            scope="playground",
            timeout_seconds=request.timeout_seconds,
            wait_selector=request.wait_for_selector,
            allow_request=is_request_allowed,
        )
        return page.html, page.http_status

    # Redirects stay off: a 302 to an internal address would sidestep the allow-list.
    with (
        httpx.Client(
            timeout=request.timeout_seconds,
            follow_redirects=False,
            headers={"User-Agent": DEFAULT_USER_AGENT},
        ) as client,
        client.stream("GET", request.url) as response,
    ):
        chunks: list[bytes] = []
        size = 0
        for chunk in response.iter_bytes():
            chunks.append(chunk)
            size += len(chunk)
            if size >= MAX_BODY_BYTES:
                break
        body = b"".join(chunks)[:MAX_BODY_BYTES]
        return body.decode(response.encoding or "utf-8", errors="replace"), response.status_code


def _inspect(soup: BeautifulSoup, name: str, selector: str) -> dict[str, Any]:
    try:
        matches = soup.select(selector)
    except Exception as exc:  # soupsieve raises several parser-specific errors
        return {"name": name, "selector": selector, "count": 0, "error": str(exc)[:200]}

    def text(node: Tag) -> str:
        return node.get_text(" ", strip=True)[:TEXT_LIMIT]

    first_text = text(matches[0]) if matches else ""
    return {
        "name": name,
        "selector": selector,
        "count": len(matches),
        "values": [text(node) for node in matches[:SAMPLE_LIMIT]],
        "markup": [str(node)[:MARKUP_LIMIT] for node in matches[:SAMPLE_LIMIT]],
        "parsed_price": str(parse_decimal_price(first_text)) if first_text else None,
        "error": "",
    }


def run_playground(request: PlaygroundRequest) -> PlaygroundResult:
    started = time.perf_counter()
    if request.html is not None:
        html, status, origin = request.html, None, "html"
    else:
        html, status = _fetch(request)
        origin = "url"
    fetched = time.perf_counter()

    soup = BeautifulSoup(html, "lxml")
    result = PlaygroundResult(
        origin=origin,
        http_status=status,
        html_bytes=len(html.encode("utf-8")),
        timings_ms={},
    )

    if request.price_source == "css":
        result.results = [_inspect(soup, n, s) for n, s in request.selectors.items() if s.strip()]

    try:
        if request.price_source == "jsonld":
            offer = extract_offer_from_jsonld(html, url=request.url or "pasted-html")
        else:
            known = {
                k: v for k, v in request.selectors.items() if k in SelectorMap.model_fields and v
            }
            if not {"price", "stock"} <= known.keys():
                raise ValueError("Provide both 'price' and 'stock' selectors to extract an offer.")
            config = ScraperYamlConfig(
                slug="playground",
                competitor_slug="playground",
                engine="HTTPX_BS4",
                selectors=SelectorMap(**known),
            )
            offer = extract_offer_from_html(html, url=request.url or "pasted-html", config=config)
        result.offer = offer.model_dump(mode="json")
    except SelectorNotFoundError as exc:
        result.offer_error = f"{exc.selector_name}: {exc}"
    except (ScraperError, ValueError) as exc:
        result.offer_error = str(exc)[:300]

    done = time.perf_counter()
    result.timings_ms = {
        "fetch": int((fetched - started) * 1000),
        "parse": int((done - fetched) * 1000),
    }
    return result
