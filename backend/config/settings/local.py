"""Local Windows/Unix development settings backed by SQLite WAL."""

from config.settings.base import *  # noqa: F403
from config.settings.base import BASE_DIR

DEBUG = True

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
        "OPTIONS": {
            "timeout": 20,
        },
    }
}
