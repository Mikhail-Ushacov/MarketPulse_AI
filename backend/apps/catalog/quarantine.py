"""Operator review of prices the scraper held back as suspicious."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import PriceSnapshot
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.crm.services import evaluate_snapshot_for_incidents

_UNTRUSTED = (PriceSnapshot.QuarantineState.PENDING, PriceSnapshot.QuarantineState.REJECTED)


class NotQuarantinedError(DomainError):
    status_code = 409
    code = "NOT_QUARANTINED"
    title = "Snapshot is not awaiting review"


@transaction.atomic
def review_snapshot(snapshot: PriceSnapshot, *, accept: bool, actor: User) -> PriceSnapshot:
    """Accept (price is real) or reject (parsing mistake) a quarantined snapshot."""
    if snapshot.quarantine_state != PriceSnapshot.QuarantineState.PENDING:
        raise NotQuarantinedError()

    listing = snapshot.listing
    if not accept:
        snapshot.quarantine_state = PriceSnapshot.QuarantineState.REJECTED
        snapshot.save(update_fields=["quarantine_state", "updated_at"])
        record_audit("snapshot.quarantine.rejected", actor=actor, target=snapshot)
        return snapshot

    snapshot.quarantine_state = PriceSnapshot.QuarantineState.ACCEPTED
    snapshot.save(update_fields=["quarantine_state", "updated_at"])

    # Only the newest trusted observation may move the listing's current price.
    has_newer = (
        PriceSnapshot.objects.filter(listing=listing, scraped_at__gt=snapshot.scraped_at)
        .exclude(quarantine_state__in=_UNTRUSTED)
        .exists()
    )
    if not has_newer:
        previous = (listing.last_price, listing.last_old_price, listing.last_in_stock)
        listing.last_price = snapshot.price
        listing.last_old_price = snapshot.old_price
        listing.last_in_stock = snapshot.in_stock
        listing.last_checked_at = timezone.now()
        listing.save(
            update_fields=[
                "last_price",
                "last_old_price",
                "last_in_stock",
                "last_checked_at",
                "updated_at",
            ]
        )
        evaluate_snapshot_for_incidents(
            snapshot,
            previous_price=previous[0],
            previous_old_price=previous[1],
            previous_in_stock=previous[2],
        )
    record_audit("snapshot.quarantine.accepted", actor=actor, target=snapshot)
    return snapshot
