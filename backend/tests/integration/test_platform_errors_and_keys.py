"""RFC 9457 error format, request ids, throttling and scoped API keys."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import ServiceApiKey, User
from apps.common.models import AuditEvent

pytestmark = pytest.mark.django_db


def _login(client: APIClient, user: User) -> None:
    client.force_authenticate(user=user)


def test_validation_error_is_problem_json(api_client: APIClient, admin_user: User) -> None:
    _login(api_client, admin_user)
    res = api_client.post(reverse("product-list"), {"sku": ""}, format="json")

    assert res.status_code == status.HTTP_400_BAD_REQUEST
    assert res["Content-Type"].startswith("application/problem+json")
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["status"] == 400
    assert {err["field"] for err in body["errors"]} >= {"sku", "title"}
    assert body["request_id"] == res["X-Request-ID"]


def test_incoming_request_id_is_propagated(api_client: APIClient) -> None:
    res = api_client.get(reverse("api-health"), HTTP_X_REQUEST_ID="trace-abc-123456")
    assert res["X-Request-ID"] == "trace-abc-123456"

    res = api_client.get(reverse("api-health"), HTTP_X_REQUEST_ID="bad id\r\nX: y")
    assert res["X-Request-ID"] != "bad id\r\nX: y"
    assert len(res["X-Request-ID"]) == 32


def test_unauthenticated_request_returns_problem(api_client: APIClient) -> None:
    res = api_client.get(reverse("product-list"))
    assert res.status_code == status.HTTP_401_UNAUTHORIZED
    assert res.json()["code"] == "NOT_AUTHENTICATED"


def test_login_is_throttled(api_client: APIClient, operator_user: User) -> None:
    url = reverse("token-obtain-pair")
    payload = {"username": operator_user.username, "password": "wrong-password"}
    codes = [api_client.post(url, payload, format="json").status_code for _ in range(12)]

    assert codes[0] == status.HTTP_401_UNAUTHORIZED
    assert codes[-1] == status.HTTP_429_TOO_MANY_REQUESTS
    throttled = api_client.post(url, payload, format="json")
    assert throttled.json()["code"] == "THROTTLED"
    assert "Retry-After" in throttled


def test_only_admin_can_manage_keys(api_client: APIClient, operator_user: User) -> None:
    _login(api_client, operator_user)
    res = api_client.post(
        reverse("api-key-list"), {"name": "ci", "scopes": ["catalog:read"]}, format="json"
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN


def test_key_lifecycle_and_scopes(api_client: APIClient, admin_user: User) -> None:
    _login(api_client, admin_user)
    created = api_client.post(
        reverse("api-key-list"),
        {"name": "erp-sync", "scopes": ["catalog:read"], "rate_limit_rpm": 50},
        format="json",
    )
    assert created.status_code == status.HTTP_201_CREATED
    token = created.json()["token"]
    assert token.startswith("mpk_")

    stored = ServiceApiKey.objects.get()
    assert token.split("_")[2] not in stored.secret_hash
    assert "token" not in api_client.get(reverse("api-key-list")).json()["results"][0]

    key_client = APIClient()
    key_client.credentials(HTTP_X_API_KEY=token)
    assert key_client.get(reverse("product-list")).status_code == status.HTTP_200_OK

    forbidden = key_client.post(reverse("product-list"), {"sku": "X"}, format="json")
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN
    # A key never inherits a human role, so admin-only endpoints stay closed.
    assert key_client.get(reverse("api-key-list")).status_code == status.HTTP_403_FORBIDDEN
    assert key_client.get(reverse("incident-list")).status_code == status.HTTP_403_FORBIDDEN

    stored.refresh_from_db()
    assert stored.last_used_at is not None

    revoke = api_client.delete(reverse("api-key-detail", kwargs={"pk": str(stored.pk)}))
    assert revoke.status_code == status.HTTP_204_NO_CONTENT
    assert key_client.get(reverse("product-list")).status_code == status.HTTP_401_UNAUTHORIZED

    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {"apikey.created", "apikey.revoked"} <= actions


def test_expired_and_malformed_keys_rejected(admin_user: User) -> None:
    key, token = ServiceApiKey.issue(
        name="old",
        scopes=["catalog:read"],
        created_by=admin_user,
        expires_at=timezone.now() + timedelta(seconds=30),
    )
    ServiceApiKey.objects.filter(pk=key.pk).update(expires_at=timezone.now() - timedelta(days=1))

    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token)
    assert client.get(reverse("product-list")).status_code == status.HTTP_401_UNAUTHORIZED

    client.credentials(HTTP_X_API_KEY="mpk_deadbeef_wrong")
    assert client.get(reverse("product-list")).status_code == status.HTTP_401_UNAUTHORIZED
    client.credentials(HTTP_X_API_KEY="not-a-key")
    assert client.get(reverse("product-list")).status_code == status.HTTP_401_UNAUTHORIZED


def test_api_key_has_its_own_rate_limit(admin_user: User) -> None:
    _, token = ServiceApiKey.issue(
        name="burst", scopes=["catalog:read"], created_by=admin_user, rate_limit_rpm=3
    )
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=token)
    codes = [client.get(reverse("product-list")).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
