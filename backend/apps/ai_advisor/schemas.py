"""Pydantic v2 response schemas enforced on Gemini structured JSON output."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SentimentSummarySchema(BaseModel):
    """Structured clustering of competitor customer reviews."""

    overall_tone: Literal["POSITIVE", "MIXED", "NEGATIVE", "INSUFFICIENT_DATA"]
    key_complaints: list[str] = Field(default_factory=list)
    key_strengths: list[str] = Field(default_factory=list)


class GeminiIncidentAnalysisSchema(BaseModel):
    """Strict structured output contract requested from Gemini."""

    recommended_action: Literal[
        "MATCH_PRICE",
        "HOLD_PRICE",
        "HIGHLIGHT_VALUE",
        "FIX_SELECTOR",
    ]
    suggested_price: float | None = Field(
        default=None,
        description="Recommended SKU price in target currency if price change helps, else null.",
    )
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=10, max_length=1800)
    sentiment_summary: SentimentSummarySchema
