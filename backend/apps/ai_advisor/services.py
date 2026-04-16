"""Gemini API integration via google-genai with margin-floor business guardrails."""

from __future__ import annotations

import json
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from apps.accounts.models import User
from apps.ai_advisor.exceptions import AINotConfiguredError, AIProviderError
from apps.ai_advisor.models import AIRecommendation
from apps.ai_advisor.schemas import GeminiIncidentAnalysisSchema
from apps.catalog.models import PriceSnapshot
from apps.crm.models import IncidentNote, PriceIncident


def compute_min_safe_price(cost_price: Decimal, min_margin_pct: Decimal) -> Decimal:
    """Calculate minimum retail price preserving target gross margin over cost."""
    factor = Decimal("1.00") + (min_margin_pct / Decimal("100"))
    return (cost_price * factor).quantize(Decimal("0.01"))


def _build_incident_prompt(incident: PriceIncident) -> str:
    listing = incident.listing
    product = listing.product
    min_safe = compute_min_safe_price(product.cost_price, product.min_margin_pct)

    recent_snaps = list(
        PriceSnapshot.objects.filter(listing=listing)
        .exclude(quarantine_state__in=["PENDING", "REJECTED"])
        .order_by("-scraped_at")[:7]
        .values("price", "in_stock", "rating", "scraped_at")
    )
    trend = [
        {
            "date": s["scraped_at"].strftime("%Y-%m-%d"),
            "price": str(s["price"]),
            "in_stock": s["in_stock"],
        }
        for s in recent_snaps
    ]
    reviews = (
        incident.trigger_snapshot.raw_reviews_sample
        if incident.trigger_snapshot is not None
        else []
    )

    context = {
        "incident_type": incident.incident_type,
        "severity": incident.severity,
        "summary": incident.summary,
        "sku": product.sku,
        "title": product.title,
        "currency": product.currency,
        "our_price": str(product.our_price),
        "cost_price": str(product.cost_price),
        "min_margin_pct": str(product.min_margin_pct),
        "min_safe_price": str(min_safe),
        "competitor": listing.competitor.name,
        "competitor_price": str(incident.competitor_price)
        if incident.competitor_price is not None
        else None,
        "price_delta_pct": str(incident.price_delta_pct)
        if incident.price_delta_pct is not None
        else None,
        "recent_price_trend": trend,
        "competitor_reviews": reviews,
    }
    return (
        "You are an e-commerce pricing strategist and ScraperOps assistant.\n"
        "Analyze the structured incident payload below and return a concise JSON recommendation.\n"
        "Rules:\n"
        "- If incident_type is SELECTOR_BROKEN, set recommended_action='FIX_SELECTOR' "
        "and suggested_price=null.\n"
        "- Never recommend a suggested_price below min_safe_price unless strictly justified "
        "as a temporary loss-leader; prefer HOLD_PRICE or HIGHLIGHT_VALUE if competitor "
        "undercuts below our margin floor.\n"
        "- Summarize customer complaints/strengths only from provided competitor_reviews.\n\n"
        f"INCIDENT_CONTEXT:\n{json.dumps(context, ensure_ascii=False, indent=2)}"
    )


def analyze_incident_with_gemini(
    incident: PriceIncident,
    *,
    actor: User | None = None,
) -> AIRecommendation:
    """Run real Gemini structured analysis for a CRM incident and persist results.

    Raises AINotConfiguredError when GEMINI_API_KEY is unset (no simulated fallback).
    """
    api_key = str(getattr(settings, "GEMINI_API_KEY", "")).strip()
    if not api_key:
        raise AINotConfiguredError(
            "GEMINI_API_KEY is not set in environment; configure it to run AI analysis."
        )

    model_name = str(getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")).strip()
    prompt = _build_incident_prompt(incident)

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=GeminiIncidentAnalysisSchema,
                temperature=0.2,
            ),
        )
    except APIError as exc:
        raise AIProviderError(f"Gemini API error: {exc}") from exc
    except Exception as exc:
        raise AIProviderError(f"Failed calling Gemini SDK: {exc}") from exc

    parsed: GeminiIncidentAnalysisSchema | None = None
    if isinstance(response.parsed, GeminiIncidentAnalysisSchema):
        parsed = response.parsed
    elif response.text:
        try:
            parsed = GeminiIncidentAnalysisSchema.model_validate_json(response.text)
        except ValidationError as exc:
            raise AIProviderError(f"Gemini returned invalid JSON schema: {exc}") from exc

    if parsed is None:
        raise AIProviderError("Gemini returned an empty response.")

    product = incident.listing.product
    min_safe = compute_min_safe_price(product.cost_price, product.min_margin_pct)
    suggested_dec: Decimal | None = None
    respects_floor = True
    if parsed.suggested_price is not None:
        suggested_dec = Decimal(str(parsed.suggested_price)).quantize(Decimal("0.01"))
        respects_floor = suggested_dec >= min_safe

    usage = getattr(response, "usage_metadata", None)
    prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
    output_tokens = getattr(usage, "candidates_token_count", None) if usage else None

    with transaction.atomic():
        recommendation, _ = AIRecommendation.objects.update_or_create(
            incident=incident,
            defaults={
                "model_name": model_name,
                "recommended_action": parsed.recommended_action,
                "suggested_price": suggested_dec,
                "min_safe_price": min_safe,
                "respects_margin_floor": respects_floor,
                "sentiment_summary": parsed.sentiment_summary.model_dump(),
                "rationale": parsed.rationale,
                "confidence": parsed.confidence,
                "prompt_tokens": prompt_tokens,
                "output_tokens": output_tokens,
            },
        )
        IncidentNote.objects.create(
            incident=incident,
            author=actor,
            note_type=IncidentNote.NoteType.AI_GENERATED,
            body=(
                f"Gemini ({model_name}) recommended {parsed.recommended_action} "
                f"(confidence={parsed.confidence:.2f}, suggested_price={suggested_dec})."
            ),
        )

    return recommendation
