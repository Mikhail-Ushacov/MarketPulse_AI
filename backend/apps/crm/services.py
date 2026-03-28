"""CRM state machine, incident deduplication, and post-scrape anomaly evaluation."""

from __future__ import annotations

from decimal import Decimal
from functools import partial
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing, PriceSnapshot
from apps.common.exceptions import DomainError
from apps.crm.models import IncidentNote, PriceIncident
from apps.integrations.tasks import dispatch_incident_notifications_task
from apps.scrapers.models import ScrapeRun

OPEN_STATUSES = (PriceIncident.Status.NEW, PriceIncident.Status.INVESTIGATING)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    PriceIncident.Status.NEW: {
        PriceIncident.Status.INVESTIGATING,
        PriceIncident.Status.ACTION_TAKEN,
        PriceIncident.Status.DISMISSED,
    },
    PriceIncident.Status.INVESTIGATING: {
        PriceIncident.Status.NEW,
        PriceIncident.Status.ACTION_TAKEN,
        PriceIncident.Status.DISMISSED,
    },
    PriceIncident.Status.ACTION_TAKEN: {
        PriceIncident.Status.INVESTIGATING,
    },
    PriceIncident.Status.DISMISSED: {
        PriceIncident.Status.INVESTIGATING,
    },
}


class InvalidIncidentTransitionError(DomainError, ValueError):
    """Raised when an operator attempts an invalid CRM status transition."""

    status_code = 409
    code = "INVALID_TRANSITION"
    title = "Status transition not allowed"


@transaction.atomic
def transition_incident(
    incident: PriceIncident,
    *,
    new_status: str,
    actor: User | None = None,
    comment: str = "",
) -> PriceIncident:
    """Validate and apply a CRM status transition with an audit trail note."""
    if new_status == incident.status:
        return incident

    allowed = ALLOWED_TRANSITIONS.get(incident.status, set())
    if new_status not in allowed:
        raise InvalidIncidentTransitionError(
            f"Transition from {incident.status} to {new_status} is not allowed."
        )

    old_status = incident.status
    incident.status = new_status
    if new_status in {PriceIncident.Status.ACTION_TAKEN, PriceIncident.Status.DISMISSED}:
        incident.resolved_at = timezone.now()
    else:
        incident.resolved_at = None
    incident.save(update_fields=["status", "resolved_at", "updated_at"])

    note_body = f"Status changed: {old_status} -> {new_status}."
    if comment.strip():
        note_body = f"{note_body}\n{comment.strip()}"

    IncidentNote.objects.create(
        incident=incident,
        author=actor,
        note_type=IncidentNote.NoteType.STATUS_CHANGE,
        body=note_body,
    )
    return incident


def _count_negative_reviews(reviews_sample: list[dict[str, Any]]) -> int:
    negative = 0
    for rev in reviews_sample:
        raw_score = str(rev.get("score", "") or rev.get("rating", ""))
        digits = "".join(ch for ch in raw_score.split("/")[0] if ch.isdigit() or ch == ".")
        try:
            if digits and float(digits) <= 3.0:
                negative += 1
        except ValueError:
            continue
    return negative


@transaction.atomic
def evaluate_snapshot_for_incidents(
    snapshot: PriceSnapshot,
    *,
    previous_price: Decimal | None,
    previous_in_stock: bool | None,
    previous_old_price: Decimal | None = None,
) -> list[PriceIncident]:
    """Detect price drops, margin breaches, stock outages, and negative review spikes.

    Deduplicates against currently open incidents for the same listing and type so
    repeated scheduled scrapes update context instead of flooding the CRM queue.
    """
    listing = snapshot.listing
    product = listing.product
    created_or_updated: list[PriceIncident] = []

    # 1. Price Drop / Margin Breach
    drop_vs_prev_pct = Decimal("0.00")
    if previous_price is not None and previous_price > 0 and snapshot.price < previous_price:
        drop_vs_prev_pct = (
            ((previous_price - snapshot.price) / previous_price) * Decimal("100")
        ).quantize(Decimal("0.01"))

    undercut_vs_our_pct = Decimal("0.00")
    if product.our_price > 0 and snapshot.price < product.our_price:
        undercut_vs_our_pct = (
            ((product.our_price - snapshot.price) / product.our_price) * Decimal("100")
        ).quantize(Decimal("0.01"))

    margin_floor_price = (
        product.cost_price * (Decimal("1.00") + product.min_margin_pct / Decimal("100"))
    ).quantize(Decimal("0.01"))

    breaches_drop_rule = drop_vs_prev_pct >= listing.alert_drop_pct
    breaches_undercut_rule = undercut_vs_our_pct >= listing.alert_drop_pct
    price_rule_breached = breaches_drop_rule or breaches_undercut_rule

    if price_rule_breached:
        severity = (
            PriceIncident.Severity.CRITICAL
            if snapshot.price < margin_floor_price
            else PriceIncident.Severity.HIGH
        )
        delta = -max(drop_vs_prev_pct, undercut_vs_our_pct)
        existing_price_inc = PriceIncident.objects.filter(
            listing=listing,
            incident_type=PriceIncident.IncidentType.PRICE_DROP,
            status__in=OPEN_STATUSES,
        ).first()

        summary = (
            f"{listing.competitor.name} price is {snapshot.price} {product.currency} "
            f"(our price: {product.our_price}, margin floor: {margin_floor_price})."
        )
        if existing_price_inc is not None:
            existing_price_inc.trigger_snapshot = snapshot
            existing_price_inc.competitor_price = snapshot.price
            existing_price_inc.price_delta_pct = delta
            existing_price_inc.severity = severity
            existing_price_inc.summary = summary
            existing_price_inc.save()
            IncidentNote.objects.create(
                incident=existing_price_inc,
                note_type=IncidentNote.NoteType.STATUS_CHANGE,
                body=f"Latest scrape confirmed price at {snapshot.price} ({delta}%).",
            )
            created_or_updated.append(existing_price_inc)
        else:
            inc = PriceIncident.objects.create(
                listing=listing,
                trigger_snapshot=snapshot,
                trigger_run=snapshot.scrape_run,
                incident_type=PriceIncident.IncidentType.PRICE_DROP,
                severity=severity,
                title=f"{product.sku}: Competitor undercut to {snapshot.price} {product.currency}",
                summary=summary,
                price_delta_pct=delta,
                competitor_price=snapshot.price,
                our_price_at_trigger=product.our_price,
            )
            created_or_updated.append(inc)

    # 2. Stock Outage (or restock note on existing open incident)
    if previous_in_stock is True and snapshot.in_stock is False:
        inc, created = PriceIncident.objects.get_or_create(
            listing=listing,
            incident_type=PriceIncident.IncidentType.OUT_OF_STOCK,
            status__in=OPEN_STATUSES,
            defaults={
                "trigger_snapshot": snapshot,
                "trigger_run": snapshot.scrape_run,
                "severity": PriceIncident.Severity.MEDIUM,
                "title": f"{product.sku}: Competitor out of stock at {listing.competitor.name}",
                "summary": (
                    f"{listing.competitor.name} ran out of stock. Opportunity to hold price "
                    "or capture organic demand."
                ),
                "competitor_price": snapshot.price,
                "our_price_at_trigger": product.our_price,
            },
        )
        if created:
            created_or_updated.append(inc)
            transaction.on_commit(partial(dispatch_incident_notifications_task, str(inc.id)))
    elif previous_in_stock is False and snapshot.in_stock is True:
        open_oos = PriceIncident.objects.filter(
            listing=listing,
            incident_type=PriceIncident.IncidentType.OUT_OF_STOCK,
            status__in=OPEN_STATUSES,
        ).first()
        if open_oos is not None:
            IncidentNote.objects.create(
                incident=open_oos,
                note_type=IncidentNote.NoteType.STATUS_CHANGE,
                body=f"Competitor restocked at {snapshot.price} {product.currency}.",
            )

    # 3. Negative Review Spike
    neg_count = _count_negative_reviews(list(snapshot.raw_reviews_sample))
    low_rating = snapshot.rating is not None and snapshot.rating <= Decimal("3.50")
    if neg_count >= 2 or low_rating:
        existing_rev = PriceIncident.objects.filter(
            listing=listing,
            incident_type=PriceIncident.IncidentType.NEGATIVE_REVIEWS,
            status__in=OPEN_STATUSES,
        ).first()
        if existing_rev is None:
            inc = PriceIncident.objects.create(
                listing=listing,
                trigger_snapshot=snapshot,
                trigger_run=snapshot.scrape_run,
                incident_type=PriceIncident.IncidentType.NEGATIVE_REVIEWS,
                severity=PriceIncident.Severity.LOW,
                title=f"{product.sku}: Negative review signal on {listing.competitor.name}",
                summary=(
                    f"Detected {neg_count} negative review(s) in sample "
                    f"(rating={snapshot.rating}). Use Gemini Advisor to extract complaints."
                ),
                competitor_price=snapshot.price,
                our_price_at_trigger=product.our_price,
            )
            transaction.on_commit(partial(dispatch_incident_notifications_task, str(inc.id)))
            created_or_updated.append(inc)

    # 4. Promotion: a "was/now" price appeared. Skipped when a price rule already fired,
    # because the price-drop incident covers the same event.
    promo_open = PriceIncident.objects.filter(
        listing=listing,
        incident_type=PriceIncident.IncidentType.PROMO_STARTED,
        status__in=OPEN_STATUSES,
    ).first()
    if snapshot.old_price is not None and snapshot.old_price > snapshot.price:
        depth = (
            (snapshot.old_price - snapshot.price) / snapshot.old_price * Decimal("100")
        ).quantize(Decimal("0.01"))
        starts_now = previous_old_price is None and depth >= listing.alert_drop_pct
        if starts_now and not price_rule_breached and promo_open is None:
            inc = PriceIncident.objects.create(
                listing=listing,
                trigger_snapshot=snapshot,
                trigger_run=snapshot.scrape_run,
                incident_type=PriceIncident.IncidentType.PROMO_STARTED,
                severity=PriceIncident.Severity.MEDIUM,
                title=f"{product.sku}: {listing.competitor.name} promo at -{depth}%",
                summary=(
                    f"{listing.competitor.name} shows {snapshot.price} {product.currency} "
                    f"(was {snapshot.old_price}). Our price: {product.our_price}."
                ),
                price_delta_pct=-depth,
                competitor_price=snapshot.price,
                our_price_at_trigger=product.our_price,
            )
            transaction.on_commit(partial(dispatch_incident_notifications_task, str(inc.id)))
            created_or_updated.append(inc)
    elif previous_old_price is not None and snapshot.old_price is None and promo_open is not None:
        IncidentNote.objects.create(
            incident=promo_open,
            note_type=IncidentNote.NoteType.STATUS_CHANGE,
            body=f"Promotion ended; competitor price is back to {snapshot.price}.",
        )

    return created_or_updated


@transaction.atomic
def create_layout_drift_incident(
    *,
    listing: CompetitorListing,
    run: ScrapeRun,
    distance: int,
) -> PriceIncident:
    """Early warning: the page looks different although the selectors still match."""
    existing = PriceIncident.objects.filter(
        listing=listing,
        incident_type=PriceIncident.IncidentType.LAYOUT_DRIFT,
        status__in=OPEN_STATUSES,
    ).first()
    summary = (
        f"The {listing.competitor.name} page differs from the previous scrape "
        f"({distance}/64 perceptual-hash bits). Selectors still match, but verify them."
    )
    if existing is not None:
        existing.trigger_run = run
        existing.summary = summary
        existing.save(update_fields=["trigger_run", "summary", "updated_at"])
        return existing

    inc = PriceIncident.objects.create(
        listing=listing,
        trigger_run=run,
        incident_type=PriceIncident.IncidentType.LAYOUT_DRIFT,
        severity=PriceIncident.Severity.LOW,
        title=f"{listing.product.sku}: {listing.competitor.name} layout changed",
        summary=summary,
        our_price_at_trigger=listing.product.our_price,
    )
    transaction.on_commit(partial(dispatch_incident_notifications_task, str(inc.id)))
    return inc


@transaction.atomic
def create_selector_broken_incident(
    *,
    listing: CompetitorListing,
    run: ScrapeRun,
    error_message: str,
) -> PriceIncident:
    """Create or update an open SELECTOR_BROKEN CRM incident for ScraperOps."""
    existing = PriceIncident.objects.filter(
        listing=listing,
        incident_type=PriceIncident.IncidentType.SELECTOR_BROKEN,
        status__in=OPEN_STATUSES,
    ).first()
    if existing is not None:
        existing.trigger_run = run
        existing.summary = error_message
        existing.save(update_fields=["trigger_run", "summary", "updated_at"])
        IncidentNote.objects.create(
            incident=existing,
            note_type=IncidentNote.NoteType.STATUS_CHANGE,
            body=f"Repeated selector failure in run {run.id}: {error_message}",
        )
        return existing

    inc = PriceIncident.objects.create(
        listing=listing,
        trigger_run=run,
        incident_type=PriceIncident.IncidentType.SELECTOR_BROKEN,
        severity=PriceIncident.Severity.HIGH,
        title=f"{listing.product.sku}: Broken CSS selector on {listing.competitor.name}",
        summary=error_message,
        our_price_at_trigger=listing.product.our_price,
    )
    transaction.on_commit(partial(dispatch_incident_notifications_task, str(inc.id)))
    return inc
