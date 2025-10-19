"""Accounts application configuration."""

from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """AppConfig for authentication, RBAC, and Telegram identity linking."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"