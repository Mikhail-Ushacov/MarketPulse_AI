"""TOTP enrolment and verification (RFC 6238) with single-use recovery codes."""

from __future__ import annotations

import hmac
import io
import time

import pyotp
import qrcode
from django.db import transaction
from django.utils import timezone
from qrcode.image.svg import SvgPathImage

from apps.accounts.models import TotpDevice, User, hash_recovery_code
from apps.common.exceptions import DomainError

ISSUER = "MarketPulse AI"
_STEP_SECONDS = 30


class OtpRequiredError(DomainError):
    status_code = 401
    code = "OTP_REQUIRED"
    title = "A one-time code is required"


class InvalidOtpError(DomainError):
    status_code = 401
    code = "OTP_INVALID"
    title = "The one-time code is not valid"


class TwoFactorStateError(DomainError):
    status_code = 409
    code = "TWO_FACTOR_STATE"
    title = "Two-factor authentication is in the wrong state for this action"


def has_active_totp(user: User) -> bool:
    device = getattr(user, "totp_device", None)
    return device is not None and device.is_active


def begin_enrolment(user: User) -> tuple[TotpDevice, str, str]:
    """Create or reset a pending device. Returns it with the otpauth URI and a QR as SVG."""
    if has_active_totp(user):
        raise TwoFactorStateError("Two-factor authentication is already enabled.")
    device, _ = TotpDevice.objects.update_or_create(
        user=user, defaults={"secret": pyotp.random_base32(), "confirmed_at": None}
    )
    uri = pyotp.TOTP(device.secret).provisioning_uri(name=user.username, issuer_name=ISSUER)
    buffer = io.BytesIO()
    qrcode.make(uri, image_factory=SvgPathImage).save(buffer)
    return device, uri, buffer.getvalue().decode("utf-8")


def _matches_current_window(device: TotpDevice, code: str) -> bool:
    totp = pyotp.TOTP(device.secret)
    now_step = int(time.time()) // _STEP_SECONDS
    # WHY: accept one step either side for clock drift, but never a step at or
    # below the last accepted one, otherwise a sniffed code is replayable.
    # ЧОМУ: допускаємо дрейф годинника на ±1 крок, але не крок, що вже був
    # використаний, інакше підслуханий код можна повторити.
    for step in (now_step - 1, now_step, now_step + 1):
        if step <= device.last_used_step:
            continue
        if hmac.compare_digest(totp.at(step * _STEP_SECONDS), code):
            device.last_used_step = step
            device.save(update_fields=["last_used_step", "updated_at"])
            return True
    return False


def confirm_enrolment(user: User, code: str) -> list[str]:
    device = getattr(user, "totp_device", None)
    if device is None or device.is_active:
        raise TwoFactorStateError("There is no pending two-factor setup to confirm.")
    if not _matches_current_window(device, code.strip()):
        raise InvalidOtpError
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed_at", "updated_at"])
    codes: list[str] = device.issue_recovery_codes()
    return codes


@transaction.atomic
def verify_login_code(user: User, code: str) -> None:
    """Accept either a current TOTP code or an unused recovery code."""
    device = TotpDevice.objects.select_for_update().get(user=user)
    code = code.strip()
    if _matches_current_window(device, code):
        return
    digest = hash_recovery_code(code)
    if digest in device.recovery_hashes:
        device.recovery_hashes = [h for h in device.recovery_hashes if h != digest]
        device.save(update_fields=["recovery_hashes", "updated_at"])
        return
    raise InvalidOtpError


def disable(user: User, code: str) -> None:
    if not has_active_totp(user):
        raise TwoFactorStateError("Two-factor authentication is not enabled.")
    verify_login_code(user, code)
    TotpDevice.objects.filter(user=user).delete()
