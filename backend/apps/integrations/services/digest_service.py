"""Weekly email digest for users who opted in under notification preferences."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.html import strip_tags

from apps.accounts.models import NotificationPreference
from apps.catalog.market_index import compute_index
from apps.crm.models import PriceChangeLog, PriceIncident
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery

SEVERITY_RANK = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def build_digest_context(*, days: int = 7) -> dict[str, Any]:
    from apps.crm.services import OPEN_STATUSES  # crm.services imports integrations.tasks

    until = timezone.now()
    since = until - timedelta(days=days)
    open_incidents = PriceIncident.objects.filter(status__in=OPEN_STATUSES)
    top = sorted(
        open_incidents.select_related("listing__product")[:50],
        key=lambda i: (SEVERITY_RANK[i.severity], -i.created_at.timestamp()),
    )[:5]
    return {
        "since": since,
        "until": until,
        "applied_changes": PriceChangeLog.objects.filter(
            status=PriceChangeLog.Status.APPLIED, decided_at__gte=since
        ).count(),
        "pending_changes": PriceChangeLog.objects.filter(
            status=PriceChangeLog.Status.PENDING_APPROVAL
        ).count(),
        "new_incidents": PriceIncident.objects.filter(created_at__gte=since).count(),
        "open_incidents": open_incidents.count(),
        "market_index": compute_index()["overall"],
        "top_incidents": top,
    }


def send_weekly_digest() -> int:
    """Send the digest to every opted-in user with an address. Returns recipients reached."""
    recipients = [
        pref.user
        for pref in NotificationPreference.objects.filter(
            channel=NotificationPreference.Channel.EMAIL, enabled=True, user__is_active=True
        ).select_related("user")
        if pref.user.email
    ]
    if not recipients:
        return 0
    context = build_digest_context()
    body = render_to_string("integrations/weekly_digest.html", context)
    sent = 0
    for user in recipients:
        message = EmailMultiAlternatives(
            subject=f"MarketPulse digest, {context['until']:%d %b}",
            body=strip_tags(body),
            to=[user.email],
        )
        message.attach_alternative(body, "text/html")
        try:
            ok = message.send() == 1
        except OSError:  # SMTP down: record the failure, keep going for the rest
            ok = False
        sent += int(ok)
        log_delivery(
            provider=IntegrationDeliveryLog.Provider.EMAIL,
            event_name="email.weekly_digest",
            target=f"user:{user.pk}",
            status=(
                IntegrationDeliveryLog.Status.DELIVERED
                if ok
                else IntegrationDeliveryLog.Status.FAILED
            ),
        )
    return sent
