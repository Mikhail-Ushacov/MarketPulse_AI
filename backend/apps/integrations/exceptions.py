"""Explicit exceptions for missing integration credentials and upstream failures."""

from __future__ import annotations


class IntegrationNotConfiguredError(RuntimeError):
    """Raised when required env credentials for a real external API are missing."""

    def __init__(self, provider: str, missing_env_vars: list[str]) -> None:
        self.provider = provider
        self.missing_env_vars = missing_env_vars
        joined = ", ".join(missing_env_vars)
        super().__init__(f"{provider} integration is not configured (missing: {joined}).")


class IntegrationDeliveryError(RuntimeError):
    """Raised when an external API request fails or returns an error status."""

    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status