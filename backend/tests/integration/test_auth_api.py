"""Integration tests for JWT auth, RBAC, healthcheck, and Telegram link codes."""

from __future__ import annotations

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import TelegramLinkToken, User


def test_jwt_login_me_and_logout_blacklist(api_client: APIClient, operator_user: User) -> None:
    token_url = reverse("token-obtain-pair")
    res = api_client.post(
        token_url,
        {"username": operator_user.username, "password": "strong-pass-123"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.data["user"]["role"] == User.Role.OPERATOR

    access = res.data["access"]
    refresh = res.data["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me_res = api_client.get(reverse("auth-me"))
    assert me_res.status_code == status.HTTP_200_OK
    assert me_res.data["username"] == operator_user.username

    logout_res = api_client.post(reverse("auth-logout"), {"refresh": refresh}, format="json")
    assert logout_res.status_code == status.HTTP_204_NO_CONTENT

    refresh_res = api_client.post(reverse("token-refresh"), {"refresh": refresh}, format="json")
    assert refresh_res.status_code == status.HTTP_401_UNAUTHORIZED


def test_telegram_link_token_lifecycle(api_client: APIClient, operator_user: User) -> None:
    api_client.force_authenticate(user=operator_user)

    res1 = api_client.post(reverse("telegram-link-create"))
    res2 = api_client.post(reverse("telegram-link-create"))
    assert res1.status_code == status.HTTP_201_CREATED
    assert res2.status_code == status.HTTP_201_CREATED

    first = TelegramLinkToken.objects.get(code=res1.data["code"])
    second = TelegramLinkToken.objects.get(code=res2.data["code"])
    assert not first.is_valid()
    assert second.is_valid()

    second.expires_at = timezone.now() - timedelta(minutes=1)
    second.save(update_fields=["expires_at"])
    assert not second.is_valid()


def test_health_endpoint_reports_unconfigured_integrations(
    api_client: APIClient,
    db: object,
) -> None:
    res = api_client.get(reverse("api-health"))
    assert res.status_code == status.HTTP_200_OK
    assert res.data["status"] == "ok"
    assert res.data["integrations"]["gemini"]["configured"] is False
    assert "GEMINI_API_KEY" in res.data["integrations"]["gemini"]["missing_env_vars"]
