"""Common app configuration responsible for registering SQLite WAL pragmas at boot."""

from django.apps import AppConfig

from config.sqlite_setup import register_sqlite_signal


class CommonConfig(AppConfig):
    """AppConfig for shared primitives and startup hooks."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.common"

    def ready(self) -> None:
        register_sqlite_signal()
