"""Built-in demo storefront app used for deterministic scraper testing."""

from django.apps import AppConfig


class SandboxConfig(AppConfig):
    """AppConfig for the local e-commerce sandbox target."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sandbox"
