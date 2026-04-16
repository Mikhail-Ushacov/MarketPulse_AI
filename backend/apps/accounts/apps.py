"""Accounts application configuration."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """AppConfig for authentication, RBAC, and Telegram identity linking."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        # Registers the OpenAPI extension for X-API-Key as an import side effect.
        from . import schema  # noqa: F401
