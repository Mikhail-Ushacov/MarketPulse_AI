"""Exceptions for AI Advisor configuration and Gemini API communication."""

from __future__ import annotations


class AINotConfiguredError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing (never replaced with fake simulation)."""


class AIProviderError(RuntimeError):
    """Raised when the Gemini API returns an upstream error or invalid payload."""