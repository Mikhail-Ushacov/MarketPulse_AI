"""Read-only demo login and the VIEWER role."""

from __future__ import annotations

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_demo_status_reflects_setting() -> None:
    client = APIClient()
    assert client.get("/api/v1/auth/demo/").json() == {"enabled": False}
    with override_settings(DEMO_MODE=True):
        assert client.get("/api/v1/auth/demo/").json() == {"enabled": True}


def test_demo_login_is_refused_when_disabled() -> None:
    response = APIClient().post("/api/v1/auth/demo/")
    assert response.status_code == 404
    assert response.json()["code"] == "DEMO_DISABLED"


@override_settings(DEMO_MODE=True)
def test_viewer_reads_but_cannot_write() -> None:
    client = APIClient()
    tokens = client.post("/api/v1/auth/demo/").json()
    assert tokens["user"]["role"] == "VIEWER"
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

    assert client.get("/api/v1/catalog/products/").status_code == 200
    assert client.get("/api/v1/crm/incidents/").status_code == 200
    created = client.post("/api/v1/catalog/products/", {"sku": "X-1", "title": "x"}, format="json")
    assert created.status_code == 403
    assert client.get("/api/v1/auth/api-keys/").status_code == 200
    assert (
        client.post(
            "/api/v1/auth/api-keys/", {"name": "k", "scopes": []}, format="json"
        ).status_code
        == 403
    )


def test_demo_user_cannot_sign_in_with_a_password() -> None:
    with override_settings(DEMO_MODE=True):
        APIClient().post("/api/v1/auth/demo/")
    user = User.objects.get(username="demo")
    assert not user.has_usable_password()


def test_reset_demo_refuses_outside_demo_mode() -> None:
    with pytest.raises(CommandError):
        call_command("reset_demo")


def test_api_reference_page_is_served() -> None:
    response = APIClient().get("/api/docs/")
    assert response.status_code == 200
    assert b"api-reference" in response.content
