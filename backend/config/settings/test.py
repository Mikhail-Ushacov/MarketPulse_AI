"""Deterministic test settings for pytest and mypy django-stubs."""

import os

from config.settings.base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-only-deterministic-secret-key-not-for-prod"
BOT_SERVICE_TOKEN = "test-bot-service-token"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

# CI runs the suite a second time against Postgres by setting TEST_DATABASE_URL.
if os.environ.get("TEST_DATABASE_URL"):
    import dj_database_url

    DATABASES["default"] = dj_database_url.parse(os.environ["TEST_DATABASE_URL"])  # type: ignore[assignment]

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

HUEY = {
    "huey_class": "huey.MemoryHuey",
    "name": "marketpulse-test",
    "immediate": True,
    "utc": True,
}
