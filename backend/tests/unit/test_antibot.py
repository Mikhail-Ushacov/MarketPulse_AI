"""Rate limiter, retry policy, proxy placeholders and YAML validation for anti-bot settings."""

from __future__ import annotations

import random

import httpx
import pytest

from apps.scrapers.antibot import (
    USER_AGENTS,
    RateLimiter,
    pick_user_agent,
    polite_get,
    resolve_env_placeholders,
)
from apps.scrapers.exceptions import InvalidScraperConfigError, ScraperFetchError
from apps.scrapers.schemas import AntiBotConfig
from apps.scrapers.services import parse_and_validate_yaml


class FakeClock:
    """Deterministic time: `sleep` advances `now`, so waits are instant and observable."""

    def __init__(self) -> None:
        self.now = 1_000.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_rate_limiter_blocks_until_the_oldest_request_leaves_the_window() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock.time, sleep=clock.sleep)

    for _ in range(3):
        assert limiter.acquire("shop", 3) == 0
        clock.now += 20

    # Requests were made at t=0, 20, 40; at t=60 the first has just left the window.
    waited = limiter.acquire("shop", 3)
    assert waited == 0

    clock.now += 0.5
    waited = limiter.acquire("shop", 3)
    assert 19 < waited < 21
    assert limiter.acquire("other-shop", 3) == 0


def test_rate_limiter_refuses_to_block_longer_than_the_cap() -> None:
    clock = FakeClock()
    limiter = RateLimiter(clock=clock.time, sleep=clock.sleep)
    limiter.acquire("shop", 1)
    with pytest.raises(ScraperFetchError, match="Local rate limit"):
        limiter.acquire("shop", 1)


def _client(*responses: httpx.Response | Exception) -> httpx.Client:
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_polite_get_honours_retry_after_then_succeeds() -> None:
    clock = FakeClock()
    client = _client(httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200))
    response = polite_get(
        client, "http://x/", scope="s", config=AntiBotConfig(max_retries=2), sleep=clock.sleep
    )
    assert response.status_code == 200
    assert clock.sleeps == [7.0]


def test_polite_get_backs_off_exponentially_without_retry_after() -> None:
    clock = FakeClock()
    client = _client(httpx.Response(503), httpx.Response(503), httpx.Response(200))
    polite_get(
        client,
        "http://x/",
        scope="s",
        config=AntiBotConfig(max_retries=2, respect_retry_after=False),
        sleep=clock.sleep,
    )
    assert clock.sleeps == [0.5, 1.0]


def test_polite_get_returns_last_response_when_retries_are_exhausted() -> None:
    clock = FakeClock()
    client = _client(httpx.Response(503), httpx.Response(503))
    response = polite_get(
        client, "http://x/", scope="s", config=AntiBotConfig(max_retries=1), sleep=clock.sleep
    )
    assert response.status_code == 503


def test_polite_get_does_not_retry_client_errors() -> None:
    clock = FakeClock()
    client = _client(httpx.Response(404))
    response = polite_get(client, "http://x/", scope="s", config=AntiBotConfig(), sleep=clock.sleep)
    assert response.status_code == 404
    assert clock.sleeps == []


def test_polite_get_wraps_persistent_network_errors() -> None:
    clock = FakeClock()
    client = _client(httpx.ConnectError("down"), httpx.ConnectError("down"))
    with pytest.raises(ScraperFetchError, match="Network error"):
        polite_get(
            client, "http://x/", scope="s", config=AntiBotConfig(max_retries=1), sleep=clock.sleep
        )


def test_proxy_placeholders_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROXY_PASS", "s3cret")
    assert (
        resolve_env_placeholders("http://u:${PROXY_PASS}@proxy:8080")
        == "http://u:s3cret@proxy:8080"
    )
    monkeypatch.delenv("PROXY_PASS")
    with pytest.raises(InvalidScraperConfigError, match="PROXY_PASS"):
        resolve_env_placeholders("http://u:${PROXY_PASS}@proxy:8080")


def test_user_agent_rotation_is_opt_in() -> None:
    fixed = pick_user_agent(AntiBotConfig())
    assert fixed.startswith("MarketPulseBot")
    rotated = {
        pick_user_agent(AntiBotConfig(rotate_user_agents=True), random.Random(seed))
        for seed in range(20)
    }
    assert rotated <= set(USER_AGENTS)
    assert len(rotated) > 1


def test_yaml_validates_anti_bot_and_cron() -> None:
    base = "slug: abc\ncompetitor_slug: shop\nengine: HTTPX_BS4\nprice_source: jsonld\n"
    config, _ = parse_and_validate_yaml(
        base
        + "anti_bot:\n  rate_limit_rpm: 20\n  jitter_ms: [100, 400]\n  rotate_user_agents: true\n"
    )
    assert config.anti_bot.rate_limit_rpm == 20
    assert config.anti_bot.jitter_ms == (100, 400)
    assert config.circuit_breaker.failure_threshold == 5

    with pytest.raises(InvalidScraperConfigError, match="jitter_ms"):
        parse_and_validate_yaml(base + "anti_bot:\n  jitter_ms: [500, 100]\n")
    with pytest.raises(InvalidScraperConfigError, match="cron"):
        parse_and_validate_yaml(base + 'schedule_cron: "every day"\n')
