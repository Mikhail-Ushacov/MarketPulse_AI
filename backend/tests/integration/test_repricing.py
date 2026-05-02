"""Repricing workflow: approvals, margin floor, rollback and rule evaluation."""

from __future__ import annotations

from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing, Product
from apps.crm.models import PriceChangeLog, RepricingRule
from apps.crm.repricing import evaluate_rule

pytestmark = pytest.mark.django_db


@pytest.fixture
def product(listing: CompetitorListing) -> Product:
    p = listing.product
    p.our_price, p.cost_price, p.min_margin_pct = Decimal("1000"), Decimal("800"), Decimal("10")
    p.save()
    listing.last_price, listing.last_in_stock = Decimal("950.00"), True
    listing.save()
    return p


def _as(client: APIClient, user: User) -> APIClient:
    client.force_authenticate(user)
    return client


def test_operator_proposes_admin_approves_and_price_is_applied(
    api_client: APIClient, product: Product, operator_user: User, admin_user: User
) -> None:
    body = {"product": str(product.pk), "new_price": "930.00", "reason": "Match market"}
    created = _as(api_client, operator_user).post("/api/v1/crm/price-changes/propose/", body)
    assert created.status_code == 201
    product.refresh_from_db()
    assert product.our_price == Decimal("1000.00")

    denied = api_client.post(f"/api/v1/crm/price-changes/{created.data['id']}/approve/", {})
    assert denied.status_code == 403

    ok = _as(api_client, admin_user).post(
        f"/api/v1/crm/price-changes/{created.data['id']}/approve/", {}
    )
    assert ok.status_code == 200 and ok.data["status"] == "APPLIED"
    product.refresh_from_db()
    assert product.our_price == Decimal("930.00")


def test_margin_floor_blocks_without_admin_override(
    api_client: APIClient, product: Product, admin_user: User
) -> None:
    client = _as(api_client, admin_user)
    change = client.post(
        "/api/v1/crm/price-changes/propose/", {"product": str(product.pk), "new_price": "850"}
    ).data
    blocked = client.post(f"/api/v1/crm/price-changes/{change['id']}/approve/", {})
    assert blocked.status_code == 422 and blocked.data["code"] == "BELOW_MARGIN_FLOOR"

    forced = client.post(
        f"/api/v1/crm/price-changes/{change['id']}/approve/",
        {"margin_override": True, "reason": "Clearance of old stock"},
    )
    assert forced.status_code == 200 and forced.data["margin_override"] is True


def test_rollback_restores_old_price_and_refuses_stale_entries(
    api_client: APIClient, product: Product, admin_user: User
) -> None:
    client = _as(api_client, admin_user)
    ids = []
    for price in ("950", "940"):
        c = client.post(
            "/api/v1/crm/price-changes/propose/", {"product": str(product.pk), "new_price": price}
        ).data
        client.post(f"/api/v1/crm/price-changes/{c['id']}/approve/", {})
        ids.append(c["id"])

    stale = client.post(f"/api/v1/crm/price-changes/{ids[0]}/rollback/")
    assert stale.status_code == 409

    fresh = client.post(f"/api/v1/crm/price-changes/{ids[1]}/rollback/")
    assert fresh.status_code == 200
    product.refresh_from_db()
    assert product.our_price == Decimal("950.00")
    assert PriceChangeLog.objects.get(pk=ids[1]).status == "ROLLED_BACK"


def test_rule_undercuts_cheapest_competitor_but_respects_floor_and_ceiling(
    product: Product,
) -> None:
    rule = RepricingRule.objects.create(
        name="Beat by 2%", strategy="BEAT_LOWEST_PCT", value=Decimal("2")
    )
    assert evaluate_rule(rule, product).target_price == Decimal("931.00")

    rule.value = Decimal("40")
    assert evaluate_rule(rule, product).target_price == Decimal("880.00")  # floor = 800 * 1.10

    rule.value, rule.ceiling_price = Decimal("0"), Decimal("900")
    assert evaluate_rule(rule, product).target_price == Decimal("900")


def test_rule_run_creates_one_pending_change_per_product(
    api_client: APIClient, product: Product, admin_user: User
) -> None:
    rule = RepricingRule.objects.create(name="Match", strategy="MATCH_LOWEST")
    client = _as(api_client, admin_user)
    preview = client.get(f"/api/v1/crm/repricing-rules/{rule.pk}/preview/")
    assert preview.data[0]["target_price"] == "950.00" and preview.data[0]["changes"] is True

    first = client.post(f"/api/v1/crm/repricing-rules/{rule.pk}/run/")
    again = client.post(f"/api/v1/crm/repricing-rules/{rule.pk}/run/")
    assert len(first.data) == 1 and again.data == []
