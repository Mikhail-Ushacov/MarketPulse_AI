"""TOTP enrolment, login with a second factor, recovery codes and session revocation."""

from __future__ import annotations

import time

import pyotp
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User

PASSWORD = "strong-pass-123"


def _login(client: APIClient, user: User, **extra: str) -> object:
    return client.post(
        reverse("token-obtain-pair"),
        {"username": user.username, "password": PASSWORD, **extra},
        format="json",
    )


def _enable(client: APIClient, user: User) -> tuple[str, list[str]]:
    """Run the full enrolment flow and return the secret with the recovery codes."""
    client.force_authenticate(user)
    setup = client.post(reverse("auth-2fa"))
    assert setup.status_code == status.HTTP_200_OK
    assert setup.data["qr_svg"].lstrip().startswith("<?xml") or "<svg" in setup.data["qr_svg"]
    secret = setup.data["secret"]
    confirm = client.put(reverse("auth-2fa"), {"code": pyotp.TOTP(secret).now()}, format="json")
    assert confirm.status_code == status.HTTP_200_OK
    client.force_authenticate(None)
    return secret, confirm.data["recovery_codes"]


def test_login_requires_otp_once_enabled(api_client: APIClient, admin_user: User) -> None:
    secret, _ = _enable(api_client, admin_user)

    missing = _login(api_client, admin_user)
    assert missing.status_code == status.HTTP_401_UNAUTHORIZED  # type: ignore[attr-defined]
    assert missing.json()["code"] == "OTP_REQUIRED"  # type: ignore[attr-defined]

    wrong = _login(api_client, admin_user, otp="000000")
    assert wrong.json()["code"] == "OTP_INVALID"  # type: ignore[attr-defined]

    # Enrolment spent the current time step, so log in with the next one.
    ok = _login(api_client, admin_user, otp=pyotp.TOTP(secret).at(time.time() + 30))
    assert ok.status_code == status.HTTP_200_OK  # type: ignore[attr-defined]
    assert ok.json()["user"]["two_factor_enabled"] is True  # type: ignore[attr-defined]


def test_totp_code_cannot_be_replayed(api_client: APIClient, admin_user: User) -> None:
    secret, _ = _enable(api_client, admin_user)
    # Enrolment already consumed the current step, so the same code must now fail.
    replay = _login(api_client, admin_user, otp=pyotp.TOTP(secret).now())
    assert replay.status_code == status.HTTP_401_UNAUTHORIZED  # type: ignore[attr-defined]


def test_recovery_code_is_single_use(api_client: APIClient, admin_user: User) -> None:
    _, codes = _enable(api_client, admin_user)
    assert len(codes) == 8
    assert _login(api_client, admin_user, otp=codes[0]).status_code == 200  # type: ignore[attr-defined]
    assert _login(api_client, admin_user, otp=codes[0]).status_code == 401  # type: ignore[attr-defined]


def test_disable_requires_valid_code(api_client: APIClient, admin_user: User) -> None:
    _, codes = _enable(api_client, admin_user)
    api_client.force_authenticate(User.objects.get(pk=admin_user.pk))
    bad = api_client.delete(reverse("auth-2fa"), {"code": "nope"}, format="json")
    assert bad.status_code == status.HTTP_401_UNAUTHORIZED
    good = api_client.delete(reverse("auth-2fa"), {"code": codes[1]}, format="json")
    assert good.status_code == status.HTTP_204_NO_CONTENT
    api_client.force_authenticate(User.objects.get(pk=admin_user.pk))
    assert api_client.get(reverse("auth-2fa")).data["enabled"] is False


def test_sessions_list_and_revoke(api_client: APIClient, operator_user: User) -> None:
    first = _login(api_client, operator_user).json()  # type: ignore[attr-defined]
    _login(api_client, operator_user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {first['access']}")

    listed = api_client.get("/api/v1/auth/sessions/")
    assert listed.status_code == status.HTTP_200_OK
    assert len(listed.data) == 2

    revoked = api_client.delete(f"/api/v1/auth/sessions/{listed.data[0]['id']}/")
    assert revoked.status_code == status.HTTP_204_NO_CONTENT
    assert len(api_client.get("/api/v1/auth/sessions/").data) == 1
    assert api_client.delete(f"/api/v1/auth/sessions/{listed.data[0]['id']}/").status_code == 404
