"""Unit tests verifying SQLite WAL pragmas and RBAC permissions."""

from __future__ import annotations

from pathlib import Path

from django.db import connections
from django.db.backends.sqlite3.base import DatabaseWrapper

from config.sqlite_setup import _configure_sqlite_pragmas


def test_sqlite_wal_applied_on_file_database(tmp_path: Path, db: object) -> None:
    db_file = tmp_path / "wal_check.sqlite3"
    wrapper = DatabaseWrapper(
        {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(db_file),
            "OPTIONS": {"timeout": 20},
            "TIME_ZONE": "UTC",
            "CONN_HEALTH_CHECKS": False,
            "CONN_MAX_AGE": 0,
            "AUTOCOMMIT": True,
            "ATOMIC_REQUESTS": False,
        }
    )
    try:
        wrapper.ensure_connection()
        _configure_sqlite_pragmas(sender=DatabaseWrapper, connection=wrapper)
        with wrapper.cursor() as cursor:
            cursor.execute("PRAGMA journal_mode;")
            mode = cursor.fetchone()[0]
            cursor.execute("PRAGMA busy_timeout;")
            timeout = cursor.fetchone()[0]
        assert str(mode).lower() == "wal"
        assert int(timeout) == 20000
    finally:
        wrapper.close()


def test_default_connection_is_healthy(db: object) -> None:
    with connections["default"].cursor() as cursor:
        cursor.execute("SELECT 1;")
        assert cursor.fetchone()[0] == 1
