"""Exceptions for AI Advisor configuration and Gemini API communication."""

from __future__ import annotations

from apps.common.exceptions import DomainError


class AINotConfiguredError(DomainError):
    """Raised when GEMINI_API_KEY is missing (never replaced with fake simulation)."""

    status_code = 503
    code = "GEMINI_NOT_CONFIGURED"
    title = "AI provider is not configured"


class AIProviderError(DomainError):
    """Raised when the Gemini API returns an upstream error or invalid payload."""

    status_code = 502
    code = "GEMINI_API_ERROR"
    title = "AI provider request failed"
