"""Watchlist: per-user SKUs with their own undercut threshold."""

from __future__ import annotations

from decimal import Decimal

from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import WatchlistItem
from tests.factories import make_listing


def test_item_is_flagged_once_gap_passes_threshold(
    api_client: APIClient, operator_user: User
) -> None:
    listing = make_listing()
    listing.last_price = Decimal("4000.00")  # we sell at 4490, so the gap is ~10.9%
    listing.save(update_fields=["last_price"])
    api_client.force_authenticate(operator_user)

    created = api_client.post(
        "/api/v1/catalog/watchlist/",
        {"product": str(listing.product_id), "threshold_pct": "5"},
        format="json",
    )
    assert created.status_code == status.HTTP_201_CREATED
    row = api_client.get("/api/v1/catalog/watchlist/").data[0]
    assert row["triggered"] is True
    assert row["gap_pct"] == 10.91

    api_client.patch(
        f"/api/v1/catalog/watchlist/{created.data['id']}/", {"threshold_pct": "20"}, format="json"
    )
    assert api_client.get("/api/v1/catalog/watchlist/").data[0]["triggered"] is False


def test_duplicate_and_foreign_items(
    api_client: APIClient, operator_user: User, admin_user: User
) -> None:
    listing = make_listing()
    WatchlistItem.objects.create(user=admin_user, product=listing.product)
    api_client.force_authenticate(operator_user)

    assert api_client.get("/api/v1/catalog/watchlist/").data == []
    body = {"product": str(listing.product_id)}
    assert api_client.post("/api/v1/catalog/watchlist/", body, format="json").status_code == 201
    assert api_client.post("/api/v1/catalog/watchlist/", body, format="json").status_code == 400


def test_viewer_cannot_write(api_client: APIClient, db: object) -> None:
    viewer = User.objects.create_user("v", password="x", role=User.Role.VIEWER)
    listing = make_listing()
    api_client.force_authenticate(viewer)
    res = api_client.post(
        "/api/v1/catalog/watchlist/", {"product": str(listing.product_id)}, format="json"
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN
