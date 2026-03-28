"""Cron evaluation for scraper profiles (`schedule_cron` is honoured per profile)."""

from __future__ import annotations

import logging
from datetime import datetime

from croniter import croniter

from apps.scrapers.models import ScraperProfile

logger = logging.getLogger(__name__)


def is_due(profile: ScraperProfile, now: datetime) -> bool:
    """True when the profile's cron expression fired since it was last dispatched."""
    base = profile.last_scheduled_at or profile.created_at
    try:
        next_fire: datetime = croniter(profile.schedule_cron, base).get_next(datetime)
    except (ValueError, KeyError):
        logger.warning("Profile %s has an invalid cron '%s'", profile.slug, profile.schedule_cron)
        return False
    return next_fire <= now
