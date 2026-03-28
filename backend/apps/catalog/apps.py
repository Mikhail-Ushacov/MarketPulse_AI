"""Catalog app managing internal SKUs, competitor listings, and price snapshots."""

from django.apps import AppConfig


class CatalogConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.catalog"
