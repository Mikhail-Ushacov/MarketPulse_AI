"""Housekeeping jobs for the catalog."""

from __future__ import annotations

from huey import crontab
from huey.contrib.djhuey import db_periodic_task

from apps.catalog.retention import rollup_old_snapshots


@db_periodic_task(crontab(hour="3", minute="30"))
def rollup_snapshots_task() -> int:
    """Nightly: fold raw snapshots older than the retention window into daily aggregates."""
    _, deleted = rollup_old_snapshots()
    return deleted
