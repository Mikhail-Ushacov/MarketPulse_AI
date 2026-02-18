"""Explicit exceptions for missing integration credentials and upstream failures."""

from __future__ import annotations

from apps.common.exceptions import DomainError


class IntegrationNotConfiguredError(DomainError):
    """Raised when required env credentials for a real external API are missing."""

    status_code = 503
    code = "INTEGRATION_NOT_CONFIGURED"
    title = "Integration is not configured"

    def __init__(self, provider: str, missing_env_vars: list[str]) -> None:
        self.provider = provider
        self.missing_env_vars = missing_env_vars
        joined = ", ".join(missing_env_vars)
        super().__init__(
            f"{provider} integration is not configured (missing: {joined}).",
            extra={"provider": provider, "missing_env_vars": missing_env_vars},
        )


class IntegrationDeliveryError(DomainError):
    """Raised when an external API request fails or returns an error status."""

    status_code = 502
    code = "INTEGRATION_DELIVERY_ERROR"
    title = "Upstream integration failed"

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status
