"""Selector healing: heuristic repair, validation, YAML edit and approval."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing
from apps.scrapers.healing import (
    heuristic_price_candidate,
    propose_selector_fix,
    replace_selector_in_yaml,
    sanitize_dom,
    validate_selector,
)
from apps.scrapers.models import ScrapeRun, SelectorHealingProposal

REDESIGNED = """
<html><head><script>var x = 1;</script></head><body>
  <div class="hero"><h1>Keychron K2 Pro</h1><span class="badge">-5%</span></div>
  <section class="buy-panel">
    <span class="old-amount">4 790,00 ₴</span>
    <strong class="amount-now">4 490,00 ₴</strong>
    <p class="availability">В наявності</p>
  </section>
</body></html>
"""

YAML = """slug: fake-profile
competitor_slug: fake-shop
engine: HTTPX_BS4
selectors:
  price: ".price-box .product-price"  # old layout
  stock: ".price-box .stock-status"
"""


@pytest.fixture
def broken_run(listing: CompetitorListing, settings: object, tmp_path: Path) -> ScrapeRun:
    settings.MEDIA_ROOT = tmp_path  # type: ignore[attr-defined]
    (tmp_path / "dom").mkdir()
    (tmp_path / "dom" / "page.html").write_text(REDESIGNED, encoding="utf-8")
    profile = listing.scraper_profile
    profile.config_yaml = YAML
    profile.save()
    listing.last_price = Decimal("4500.00")
    listing.save()
    return ScrapeRun.objects.create(
        profile=profile, listing=listing, status="SELECTOR_BROKEN", dom_snippet_path="dom/page.html"
    )


def test_heuristic_finds_current_price_not_the_crossed_out_one() -> None:
    candidate = heuristic_price_candidate(REDESIGNED, Decimal("4500.00"))
    assert candidate is not None
    assert candidate.value == Decimal("4490.00")
    assert "amount-now" in candidate.selector


def test_validation_rejects_values_far_from_history() -> None:
    ok, _, note = validate_selector(REDESIGNED, ".old-amount", Decimal("1000"))
    assert not ok and "far from" in note
    assert validate_selector(REDESIGNED, ".missing", None)[0] is False
    assert validate_selector(REDESIGNED, "div[", None)[2] == "Not a valid CSS selector."


def test_sanitize_drops_scripts_and_unlisted_attributes() -> None:
    cleaned = sanitize_dom('<div class="a" style="x" onclick="y"><script>1</script>hi</div>')
    assert "script" not in cleaned and "onclick" not in cleaned and 'class="a"' in cleaned


def test_yaml_replacement_keeps_comments_and_other_selectors() -> None:
    out = replace_selector_in_yaml(YAML, "price", ".price-box .product-price", ".amount-now")
    assert 'price: ".amount-now"' in out and "stock-status" in out


def test_proposal_is_created_then_applied_by_admin(
    broken_run: ScrapeRun, api_client: APIClient, admin_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    proposal = propose_selector_fix(
        broken_run, selector_name="price", old_selector=".price-box .product-price"
    )
    assert proposal is not None and proposal.source == "HEURISTIC"
    assert "-  price:" in proposal.yaml_diff and "+  price:" in proposal.yaml_diff
    duplicate = propose_selector_fix(
        broken_run, selector_name="price", old_selector=".price-box .product-price"
    )
    assert duplicate is None  # one pending proposal per selector

    monkeypatch.setattr("apps.scrapers.healing._rescrape", lambda _pk: None)
    api_client.force_authenticate(admin_user)
    res = api_client.post(f"/api/v1/scrapers/healing/{proposal.pk}/approve/", {})
    assert res.status_code == 200 and res.data["status"] == "APPLIED"
    broken_run.profile.refresh_from_db()
    assert "amount-now" in broken_run.profile.config_yaml

    again = api_client.post(f"/api/v1/scrapers/healing/{proposal.pk}/approve/", {})
    assert again.status_code == 409


def test_operator_cannot_approve(
    broken_run: ScrapeRun, api_client: APIClient, operator_user: User
) -> None:
    proposal = propose_selector_fix(
        broken_run, selector_name="price", old_selector=".price-box .product-price"
    )
    assert proposal is not None
    api_client.force_authenticate(operator_user)
    assert api_client.post(f"/api/v1/scrapers/healing/{proposal.pk}/approve/").status_code == 403
    assert SelectorHealingProposal.objects.get(pk=proposal.pk).status == "PENDING"


def test_profile_is_created_from_yaml_alone(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)
    config = (
        "slug: from-api\ncompetitor_slug: new-shop\ncompetitor_name: New Shop\n"
        "engine: HTTPX_BS4\nselectors:\n  price: .p\n  stock: .s\n"
    )
    res = api_client.post("/api/v1/scrapers/profiles/", {"config_yaml": config}, format="json")
    assert res.status_code == 201
    assert (res.data["slug"], res.data["engine"], res.data["competitor_name"]) == (
        "from-api",
        "HTTPX_BS4",
        "New Shop",
    )
    bad = api_client.post("/api/v1/scrapers/profiles/", {"config_yaml": "slug: x"}, format="json")
    assert bad.status_code == 400
