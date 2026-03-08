"""Automatic route and DRF ViewSet discovery backed by Django's app registry.

Any installed local app (`apps.*`) with a `urls.py` submodule participates automatically:
- Declare `API_NAMESPACE` + `VIEWSETS` to register DRF ViewSets onto the unified `/api/v1/` router.
- Declare `urlpatterns` (and optional `URL_PREFIX`) to auto-mount custom `path()` views.
"""

from __future__ import annotations

import importlib
from collections.abc import Sequence

from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.urls import URLPattern, URLResolver, include, path
from django.utils.module_loading import module_has_submodule
from rest_framework.routers import DefaultRouter
from rest_framework.viewsets import ViewSetMixin

URLItem = URLPattern | URLResolver
ViewSetSpec = tuple[str, type[ViewSetMixin], str]


def _normalize_prefix(raw: str) -> str:
    stripped = raw.strip().strip("/")
    return f"{stripped}/" if stripped else ""


def register_viewsets_into_router(
    router: DefaultRouter,
    *,
    namespace: str,
    viewsets: Sequence[ViewSetSpec],
    seen_prefixes: set[str],
    seen_basenames: set[str],
    source_module: str,
) -> None:
    """Register validated ViewSet tuples into the shared router with collision checks."""
    clean_ns = namespace.strip().strip("/")
    for route_prefix, viewset_cls, basename in viewsets:
        clean_route = route_prefix.strip().strip("/")
        full_prefix = f"{clean_ns}/{clean_route}" if clean_ns else clean_route

        if full_prefix in seen_prefixes:
            raise ImproperlyConfigured(
                f"Duplicate API route prefix '{full_prefix}' found in {source_module}."
            )
        if basename in seen_basenames:
            raise ImproperlyConfigured(
                f"Duplicate DRF basename '{basename}' found in {source_module}."
            )

        seen_prefixes.add(full_prefix)
        seen_basenames.add(basename)
        router.register(full_prefix, viewset_cls, basename=basename)


def autodiscover_app_urls(api_root_prefix: str = "api/v1/") -> list[URLItem]:
    """Scan INSTALLED_APPS (`apps.*`) and build unified Django URL patterns."""
    api_router = DefaultRouter()
    custom_includes: list[URLItem] = []
    seen_prefixes: set[str] = set()
    seen_basenames: set[str] = set()

    for app_config in apps.get_app_configs():
        if not app_config.name.startswith("apps."):
            continue
        if app_config.module is None or not module_has_submodule(app_config.module, "urls"):
            continue

        urls_module_name = f"{app_config.name}.urls"
        urls_module = importlib.import_module(urls_module_name)

        viewsets_attr: Sequence[ViewSetSpec] | None = getattr(urls_module, "VIEWSETS", None)
        if viewsets_attr:
            namespace = str(getattr(urls_module, "API_NAMESPACE", app_config.label))
            register_viewsets_into_router(
                api_router,
                namespace=namespace,
                viewsets=viewsets_attr,
                seen_prefixes=seen_prefixes,
                seen_basenames=seen_basenames,
                source_module=urls_module_name,
            )

        if hasattr(urls_module, "urlpatterns"):
            raw_prefix = str(getattr(urls_module, "URL_PREFIX", ""))
            custom_includes.append(path(_normalize_prefix(raw_prefix), include(urls_module_name)))

    normalized_api_root = _normalize_prefix(api_root_prefix)
    # Custom prefixes (e.g. /api/v1/health/, /api/v1/auth/) resolve before router root
    return [
        *custom_includes,
        path(normalized_api_root, include(api_router.urls)),
    ]
