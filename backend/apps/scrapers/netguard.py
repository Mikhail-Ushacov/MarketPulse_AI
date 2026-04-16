"""SSRF protection for features that fetch a user-supplied URL (the selector playground)."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from django.conf import settings

from apps.catalog.models import Competitor, CompetitorListing
from apps.common.exceptions import DomainError


class UrlNotAllowedError(DomainError):
    status_code = 400
    code = "URL_NOT_ALLOWED"
    title = "URL is not allowed"


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def trusted_hosts() -> set[str]:
    """Hosts that may legitimately resolve to a private address (the local sandbox)."""
    hosts = {_host(str(getattr(settings, "SANDBOX_BASE_URL", "")))}
    hosts.update(getattr(settings, "PLAYGROUND_TRUSTED_HOSTS", []))
    return {h for h in hosts if h}


def allowed_hosts() -> set[str]:
    """Competitor domains plus anything explicitly added in settings."""
    hosts = {_host(url) for url in Competitor.objects.values_list("base_url", flat=True)}
    hosts.update(_host(url) for url in CompetitorListing.objects.values_list("url", flat=True))
    hosts.update(trusted_hosts())
    hosts.update(getattr(settings, "PLAYGROUND_ALLOWED_HOSTS", []))
    return {h for h in hosts if h}


def _is_internal(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def assert_url_allowed(url: str) -> None:
    """Raise `UrlNotAllowedError` unless `url` targets a known competitor on a public address."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UrlNotAllowedError("Only absolute http(s) URLs are accepted.")

    host = parsed.hostname.lower()
    if host not in allowed_hosts():
        raise UrlNotAllowedError(f"Host '{host}' is not a tracked competitor domain.")

    try:
        infos = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UrlNotAllowedError(f"Host '{host}' does not resolve.") from exc

    if host not in trusted_hosts() and any(_is_internal(str(info[4][0])) for info in infos):
        raise UrlNotAllowedError(f"Host '{host}' resolves to a non-public address.")


def is_request_allowed(url: str) -> bool:
    """Predicate for browser sub-requests: same allow-list, no DNS round-trips per asset."""
    parsed = urlparse(url)
    if parsed.scheme in {"data", "blob", "about"}:
        return True
    return parsed.scheme in {"http", "https"} and _host(url) in allowed_hosts()
