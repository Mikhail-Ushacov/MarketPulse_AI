"""Per-profile circuit breaker: stop hammering a target that keeps failing.

States: CLOSED (normal) -> OPEN (skip runs) -> HALF_OPEN (one probe) -> CLOSED / OPEN.
Every transition is a single conditional UPDATE, so two workers can never both win it.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db.models import F
from django.utils import timezone

from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.scrapers.exceptions import ScraperError
from apps.scrapers.models import ScraperProfile
from apps.scrapers.schemas import CircuitBreakerConfig

logger = logging.getLogger(__name__)
State = ScraperProfile.CircuitState


class CircuitOpenError(ScraperError, DomainError):
    """Raised instead of running a scrape while the profile's circuit is open."""

    status_code = 409
    code = "CIRCUIT_OPEN"
    title = "Scraper circuit is open"


def before_call(profile: ScraperProfile, config: CircuitBreakerConfig) -> None:
    """Allow the call, or raise `CircuitOpenError`. May claim the half-open probe slot."""
    profile.refresh_from_db(fields=["circuit_state", "circuit_opened_at"])
    if profile.circuit_state == State.CLOSED:
        return

    now = timezone.now()
    retry_at = (profile.circuit_opened_at or now) + timedelta(seconds=config.cooldown_seconds)
    if retry_at <= now:
        # Compare-and-set on (state, opened_at): only one caller flips the row.
        claimed = ScraperProfile.objects.filter(
            pk=profile.pk,
            circuit_state=profile.circuit_state,
            circuit_opened_at=profile.circuit_opened_at,
        ).update(circuit_state=State.HALF_OPEN, circuit_opened_at=now)
        if claimed:
            profile.circuit_state = State.HALF_OPEN
            return

    raise CircuitOpenError(
        f"Circuit for '{profile.slug}' is {profile.circuit_state.lower()}; "
        f"next probe after {retry_at:%H:%M:%S} UTC.",
        extra={"profile": profile.slug, "retry_at": retry_at.isoformat()},
    )


def record_success(profile: ScraperProfile) -> None:
    ScraperProfile.objects.filter(pk=profile.pk).exclude(
        circuit_state=State.CLOSED, consecutive_failures=0
    ).update(circuit_state=State.CLOSED, consecutive_failures=0, circuit_opened_at=None)
    profile.circuit_state, profile.consecutive_failures = State.CLOSED, 0


def record_failure(profile: ScraperProfile, config: CircuitBreakerConfig) -> bool:
    """Count a failure; returns True when this call opened the circuit."""
    now = timezone.now()
    ScraperProfile.objects.filter(pk=profile.pk).update(
        consecutive_failures=F("consecutive_failures") + 1
    )
    profile.refresh_from_db(fields=["consecutive_failures", "circuit_state"])

    if profile.circuit_state == State.HALF_OPEN:
        ScraperProfile.objects.filter(pk=profile.pk, circuit_state=State.HALF_OPEN).update(
            circuit_state=State.OPEN, circuit_opened_at=now
        )
        return False  # re-opened after a failed probe; the incident already exists

    if profile.consecutive_failures >= config.failure_threshold:
        opened = ScraperProfile.objects.filter(pk=profile.pk, circuit_state=State.CLOSED).update(
            circuit_state=State.OPEN, circuit_opened_at=now
        )
        if opened:
            logger.warning(
                "Circuit opened for %s after %d consecutive failures",
                profile.slug,
                profile.consecutive_failures,
            )
            record_audit(
                "scraper.circuit.opened",
                metadata={"profile": profile.slug, "failures": profile.consecutive_failures},
            )
            return True
    return False


def reset(profile: ScraperProfile) -> None:
    """Manual override from the API: close the circuit and forget past failures."""
    ScraperProfile.objects.filter(pk=profile.pk).update(
        circuit_state=State.CLOSED, consecutive_failures=0, circuit_opened_at=None
    )
