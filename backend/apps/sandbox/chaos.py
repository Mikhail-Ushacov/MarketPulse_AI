"""Fault injection for sandbox endpoints: latency, 5xx, 429, captcha walls and broken markup."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from functools import wraps
from typing import Any

from django.core.cache import cache
from django.http import HttpRequest, HttpResponse

from apps.sandbox.models import ChaosConfig, SandboxProduct, Shop

Target = ChaosConfig.Target

# Baseline per target. TechBazaar always enforces a modest request limit, like a real shop;
# everything else is healthy until an operator changes it.
DEFAULTS: dict[str, dict[str, Any]] = {
    Target.DEMOSHOP: {},
    Target.TECHBAZAAR: {"max_rpm": 30},
    Target.WEBHOOK_SINK: {},
}

PRESETS: dict[str, dict[str, Any]] = {
    "healthy": {"label": "Healthy", "settings": {}},
    "black_friday": {
        "label": "Black Friday",
        "settings": {
            Target.DEMOSHOP: {"latency_ms": 900, "error_rate_5xx": 4, "max_rpm": 45},
            Target.TECHBAZAAR: {"latency_ms": 1200, "error_rate_5xx": 8, "max_rpm": 20},
        },
    },
    "site_redesign": {
        "label": "Site redesign",
        "settings": {
            Target.DEMOSHOP: {"broken_selectors": True},
            Target.TECHBAZAAR: {"broken_selectors": True},
        },
    },
    "flaky_cdn": {
        "label": "Flaky CDN",
        "settings": {
            Target.DEMOSHOP: {"latency_ms": 1500, "error_rate_5xx": 25},
            Target.TECHBAZAAR: {"latency_ms": 1500, "error_rate_5xx": 25},
            Target.WEBHOOK_SINK: {"error_rate_5xx": 50},
        },
    },
    "bot_wall": {
        "label": "Bot wall",
        "settings": {Target.TECHBAZAAR: {"captcha_rate": 60, "max_rpm": 10}},
    },
}

# Module-level so tests can pin the dice.
rng = random.Random()


def get_config(target: str) -> ChaosConfig:
    config, _ = ChaosConfig.objects.get_or_create(target=target, defaults=DEFAULTS.get(target, {}))
    return config


def reset_target(target: str) -> ChaosConfig:
    config = get_config(target)
    fields = {
        "latency_ms": 0,
        "error_rate_5xx": 0,
        "max_rpm": 0,
        "captcha_rate": 0,
        "broken_selectors": False,
        **DEFAULTS.get(target, {}),
    }
    for name, value in fields.items():
        setattr(config, name, value)
    config.save()
    return config


def apply_preset(name: str, *, updated_by: Any = None) -> list[ChaosConfig]:
    """Reset every target to its baseline, then layer the preset on top."""
    preset = PRESETS[name]
    result: list[ChaosConfig] = []
    for target in Target.values:
        config = reset_target(target)
        for field, value in preset["settings"].get(target, {}).items():
            setattr(config, field, value)
        config.updated_by = updated_by
        config.save()
        result.append(config)
    return result


def _over_rate_limit(config: ChaosConfig) -> int | None:
    """Return seconds until the window resets when the target is over `max_rpm`."""
    if not config.max_rpm:
        return None
    now = int(time.time())
    window = now // 60
    key = f"sandbox:rpm:{config.target}:{window}"
    cache.add(key, 0, timeout=120)
    count = cache.incr(key)
    if count > config.max_rpm:
        return max(1, (window + 1) * 60 - now)
    return None


def evaluate(config: ChaosConfig) -> HttpResponse | None:
    """Return an error response when the request should fail, else `None`."""
    retry_after = _over_rate_limit(config)
    if retry_after is not None:
        response = HttpResponse("Too Many Requests", status=429, content_type="text/plain")
        response["Retry-After"] = str(retry_after)
        return response

    if config.captcha_rate and rng.random() * 100 < config.captcha_rate:
        return HttpResponse(
            "<!doctype html><title>Verify</title>"
            '<div class="captcha-challenge">Please confirm you are not a robot.</div>',
            status=403,
        )

    if config.error_rate_5xx and rng.random() * 100 < config.error_rate_5xx:
        return HttpResponse(
            "Upstream error", status=rng.choice((500, 502, 503)), content_type="text/plain"
        )

    if config.latency_ms:
        time.sleep(config.latency_ms / 1000)
    return None


def chaos_guarded(
    target: str,
) -> Callable[[Callable[..., HttpResponse]], Callable[..., HttpResponse]]:
    """Decorator: run fault injection for `target` before the wrapped view."""

    def decorator(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
            blocked = evaluate(get_config(target))
            if blocked is not None:
                return blocked
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def is_broken(product: SandboxProduct) -> bool:
    """A page renders with drifted markup if the product or its whole shop is flagged."""
    if product.broken_selector_mode:
        return True
    return get_config(Shop(product.shop).value).broken_selectors
