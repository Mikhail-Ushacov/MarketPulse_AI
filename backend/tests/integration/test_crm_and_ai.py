"""Integration tests for CRM incident pipeline, state machine, and Gemini Advisor."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.ai_advisor.models import AIRecommendation
from apps.ai_advisor.schemas import GeminiIncidentAnalysisSchema, SentimentSummarySchema
from apps.catalog.models import CompetitorListing, Product
from apps.crm.models import IncidentNote, PriceIncident
from apps.sandbox.models import SandboxProduct
from apps.scrapers.models import ScraperProfile
from apps.scrapers.services import execute_listing_scrape


@pytest.mark.django_db(transaction=True)
def test_scrape_price_drop_creates_deduplicated_crm_incident(
    live_server: Any,
    settings: Any,
) -> None:
    settings.SANDBOX_BASE_URL = live_server.url
    call_command("seed_demo")

    sb = SandboxProduct.objects.get(slug="keychron-k2-pro")
    prod = Product.objects.get(sku=sb.sku)
    ssr_profile = ScraperProfile.objects.get(slug="demoshop-ssr")
    listing = CompetitorListing.objects.get(product=prod, scraper_profile=ssr_profile)

    PriceIncident.objects.all().delete()

    # Drop competitor price by 25% (below margin floor -> CRITICAL)
    call_command("simulate_market_shift", slug=sb.slug, price_drop_pct=25.0)
    execute_listing_scrape(str(listing.id))

    incidents = PriceIncident.objects.filter(
        listing=listing,
        incident_type=PriceIncident.IncidentType.PRICE_DROP,
    )
    assert incidents.count() == 1
    inc = incidents.first()
    assert inc is not None
    assert inc.severity == PriceIncident.Severity.CRITICAL

    # Re-running scrape updates existing open incident instead of duplicating
    execute_listing_scrape(str(listing.id))
    assert incidents.count() == 1


def test_crm_state_machine_and_notes_api(
    api_client: APIClient,
    operator_user: User,
    db: object,
) -> None:
    call_command("seed_demo")
    inc = PriceIncident.objects.first()
    assert inc is not None

    api_client.force_authenticate(user=operator_user)

    # Invalid direct jump: NEW -> ACTION_TAKEN is valid, but ACTION_TAKEN -> NEW is forbidden
    tr_url = reverse("incident-transition", kwargs={"pk": str(inc.id)})
    ok_res = api_client.post(
        tr_url,
        {"status": PriceIncident.Status.ACTION_TAKEN, "comment": "Matched price."},
        format="json",
    )
    assert ok_res.status_code == status.HTTP_200_OK
    assert ok_res.data["status"] == PriceIncident.Status.ACTION_TAKEN
    assert ok_res.data["resolved_at"] is not None

    bad_res = api_client.post(
        tr_url,
        {"status": PriceIncident.Status.NEW},
        format="json",
    )
    assert bad_res.status_code == status.HTTP_409_CONFLICT
    assert bad_res.data["code"] == "INVALID_TRANSITION"

    note_res = api_client.post(
        reverse("incident-add-note", kwargs={"pk": str(inc.id)}),
        {"body": "Monitoring competitor reaction next week."},
        format="json",
    )
    assert note_res.status_code == status.HTTP_201_CREATED
    assert IncidentNote.objects.filter(incident=inc).count() >= 2


def test_gemini_ai_analyze_fails_honestly_without_key_and_saves_when_configured(
    api_client: APIClient,
    operator_user: User,
    settings: Any,
    db: object,
) -> None:
    call_command("seed_demo")
    inc = PriceIncident.objects.filter(incident_type=PriceIncident.IncidentType.PRICE_DROP).first()
    assert inc is not None

    api_client.force_authenticate(user=operator_user)
    url = reverse("incident-ai-analyze", kwargs={"pk": str(inc.id)})

    # 1. Honest failure when GEMINI_API_KEY is missing (no fake simulation)
    settings.GEMINI_API_KEY = ""
    no_key_res = api_client.post(url)
    assert no_key_res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert no_key_res.data["code"] == "GEMINI_NOT_CONFIGURED"

    # 2. Real SDK boundary mocked only in test -> checks margin floor guardrail
    settings.GEMINI_API_KEY = "test-key"
    mock_parsed = GeminiIncidentAnalysisSchema(
        recommended_action="MATCH_PRICE",
        suggested_price=15000.00,  # Below cost+margin floor (19400 * 1.10 = 21340)
        confidence=0.87,
        rationale="Competitor undercut aggressively; consider value positioning instead.",
        sentiment_summary=SentimentSummarySchema(
            overall_tone="POSITIVE",
            key_complaints=[],
            key_strengths=["IPS Black contrast"],
        ),
    )
    fake_resp = SimpleNamespace(
        parsed=mock_parsed,
        text=None,
        usage_metadata=SimpleNamespace(prompt_token_count=310, candidates_token_count=95),
    )
    with patch("apps.ai_advisor.services.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = fake_resp
        mock_client_cls.return_value = mock_client

        res = api_client.post(url)

    assert res.status_code == status.HTTP_200_OK
    assert res.data["recommended_action"] == "MATCH_PRICE"
    assert res.data["respects_margin_floor"] is False
    assert Decimal(res.data["min_safe_price"]) == Decimal("21340.00")
    assert AIRecommendation.objects.filter(incident=inc).exists()
