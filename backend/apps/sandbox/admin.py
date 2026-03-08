"""Admin interface for manipulating demo storefront products."""

from django.contrib import admin

from apps.sandbox.models import SandboxProduct


@admin.register(SandboxProduct)
class SandboxProductAdmin(admin.ModelAdmin[SandboxProduct]):
    list_display = ("sku", "title", "price", "in_stock", "render_mode", "broken_selector_mode")
    list_filter = ("render_mode", "in_stock", "broken_selector_mode", "category")
    search_fields = ("sku", "title")
