"""Request politeness: per-competitor rate limiting, jitter, user-agent rotation, retries."""

from __future__ import annotations

import contextlib
import os
import random
import re
import time
from collections.abc import Callable, Iterator
from typing import Any

import httpx
from django.core.cache import cache

from apps.scrapers.exceptions import InvalidScraperConfigError, ScraperFetchError
from apps.scrapers.schemas import AntiBotConfig

DEFAULT_USER_AGENT = "MarketPulseBot/1.0 (+https://github.com/marketpulse-ai)"

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/17.6 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_6 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.6 Mobile/15E148 Safari/604.1",
)

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_SECONDS = 30.0
MAX_LIMITER_WAIT_SECONDS = 45.0

_ENV_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def resolve_env_placeholders(value: str) -> str:
    """Expand `${NAME}` from the environment; a missing variable is a config error."""

    def _lookup(match: re.Match[str]) -> str:
        name = match.group(1)
        resolved = os.environ.get(name)
        if resolved is None:
            raise InvalidScraperConfigError(
                f"anti_bot.proxy_url references ${{{name}}} but it is not set."
            )
        return resolved

    return _ENV_PLACEHOLDER.sub(_lookup, value)


def resolve_proxy(config: AntiBotConfig) -> str | None:
    return resolve_env_placeholders(config.proxy_url) if config.proxy_url else None


def pick_user_agent(config: AntiBotConfig, rng: random.Random | None = None) -> str:
    if not config.rotate_user_agents:
        return DEFAULT_USER_AGENT
    return (rng or random).choice(USER_AGENTS)


def jitter_pause(
    config: AntiBotConfig,
    *,
    sleep: Callable[[float], None] = time.sleep,
    rng: random.Random | None = None,
) -> float:
    low, high = config.jitter_ms
    if high == 0:
        return 0.0
    seconds = (rng or random).uniform(low, high) / 1000
    sleep(seconds)
    return seconds


class RateLimiter:
    """Sliding-window limiter keyed by competitor, shared by every worker through the cache.

    WHY: a fixed window lets a burst through at each window edge, which is exactly what
    gets scrapers banned. The window is a list of timestamps guarded by a short cache lock.
    ЧОМУ: фіксоване вікно пропускає сплеск на межі вікон - саме за це банять скрапери.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._clock = clock
        self._sleep = sleep

    @contextlib.contextmanager
    def _locked(self, key: str) -> Iterator[None]:
        lock_key = f"{key}:lock"
        deadline = self._clock() + 2.0
        while not cache.add(lock_key, 1, timeout=3):
            if self._clock() > deadline:
                break  # a crashed holder must not stall scraping; the lock expires anyway
            self._sleep(0.01)
        try:
            yield
        finally:
            cache.delete(lock_key)

    def acquire(self, scope: str, rpm: int) -> float:
        """Block until a request slot is free; returns the seconds spent waiting."""
        key = f"scraper:ratelimit:{scope}"
        waited = 0.0
        while True:
            with self._locked(key):
                now = self._clock()
                window: list[float] = [t for t in cache.get(key, []) if now - t < 60.0]
                if len(window) < rpm:
                    window.append(now)
                    cache.set(key, window, timeout=120)
                    return waited
                delay = 60.0 - (now - window[0]) + 0.01
            if waited + delay > MAX_LIMITER_WAIT_SECONDS:
                raise ScraperFetchError(
                    f"Local rate limit ({rpm}/min) for '{scope}' would block for {delay:.0f}s."
                )
            self._sleep(delay)
            waited += delay


rate_limiter = RateLimiter()


def _retry_delay(response: httpx.Response | None, attempt: int, *, respect: bool) -> float:
    if respect and response is not None:
        header = response.headers.get("Retry-After", "")
        if header.isdigit():
            return min(float(header), MAX_RETRY_AFTER_SECONDS)
    return min(0.5 * float(2**attempt), MAX_RETRY_AFTER_SECONDS)


def polite_get(
    client: httpx.Client,
    url: str,
    *,
    scope: str,
    config: AntiBotConfig,
    sleep: Callable[[float], None] = time.sleep,
    limiter: RateLimiter | None = None,
) -> httpx.Response:
    """GET with rate limiting, jitter and retries on throttling and transient 5xx."""
    limiter = limiter or rate_limiter
    last_response: httpx.Response | None = None
    last_error: httpx.RequestError | None = None

    for attempt in range(config.max_retries + 1):
        if config.rate_limit_rpm:
            limiter.acquire(scope, config.rate_limit_rpm)
        jitter_pause(config, sleep=sleep)

        try:
            response = client.get(url)
        except httpx.RequestError as exc:
            last_error, last_response = exc, None
        else:
            if response.status_code not in RETRYABLE_STATUSES:
                return response
            last_response, last_error = response, None

        if attempt < config.max_retries:
            sleep(_retry_delay(last_response, attempt, respect=config.respect_retry_after))

    if last_response is not None:
        return last_response
    raise ScraperFetchError(f"Network error fetching {url}: {last_error}")


def playwright_context_options(config: AntiBotConfig) -> dict[str, Any]:
    """Keyword arguments for `browser.new_context()` derived from the anti-bot block."""
    return {"user_agent": pick_user_agent(config)} if config.rotate_user_agents else {}


def playwright_launch_options(config: AntiBotConfig) -> dict[str, Any]:
    options: dict[str, Any] = {"headless": True}
    proxy = resolve_proxy(config)
    if proxy:
        options["proxy"] = {"server": proxy}
    return options
