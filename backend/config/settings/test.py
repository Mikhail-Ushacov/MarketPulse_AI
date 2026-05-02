"""Deterministic test settings for pytest and mypy django-stubs."""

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
