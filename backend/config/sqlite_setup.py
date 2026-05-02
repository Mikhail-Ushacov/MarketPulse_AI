"""SQLite concurrency and integrity configuration via Django connection signal.

WHY: Without WAL mode and a generous busy_timeout, running the Django API server
and Huey background thread workers against the same SQLite file on Windows
quickly triggers `sqlite3.OperationalError: database is locked`.
"""

from __future__ import annotations

from typing import Any

from django.db.backends.signals import connection_created


def _configure_sqlite_pragmas(sender: Any, connection: Any, **kwargs: Any) -> None:
    """Apply production-safe SQLite PRAGMAs whenever a new DB connection opens."""
    if connection.vendor != "sqlite":
        return

    with connection.cursor() as cursor:
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA busy_timeout=20000;")
        cursor.execute("PRAGMA foreign_keys=ON;")


def register_sqlite_signal() -> None:
    """Attach the PRAGMA handler idempotently using dispatch_uid."""
    connection_created.connect(
        _configure_sqlite_pragmas,
        dispatch_uid="marketpulse.sqlite_wal_setup",
    )
