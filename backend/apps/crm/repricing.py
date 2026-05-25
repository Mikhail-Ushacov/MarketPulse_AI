"""Price change workflow: propose, approve, apply, roll back, and rule evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from uuid import UUID

from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.ai_advisor.services import compute_min_safe_price
from apps.catalog.models import CompetitorListing, Product
from apps.common.audit import record_audit
from apps.common.exceptions import DomainError
from apps.crm.models import PriceChangeLog, PriceIncident, RepricingRule

CENT = Decimal("0.01")


class MarginFloorError(DomainError):
    status_code = 422
    code = "BELOW_MARGIN_FLOOR"
    title = "Price is below the margin floor"


class PriceChangeStateError(DomainError):
    status_code = 409
    code = "INVALID_PRICE_CHANGE_STATE"
    title = "Price change cannot be decided in its current state"


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def cheapest_competitor_price(product: Product) -> Decimal | None:
    """Lowest known in-stock competitor price, ignoring listings we have never read."""
    prices = (
        CompetitorListing.objects.filter(product=product, is_active=True, last_price__isnull=False)
        .exclude(last_in_stock=False)
        .values_list("last_price", flat=True)
    )
    return min((p for p in prices if p is not None), default=None)


def _guard_margin(
    product: Product, new_price: Decimal, *, override: bool, reason: str, actor: User
) -> None:
    floor = compute_min_safe_price(product.cost_price, product.min_margin_pct)
    if new_price >= floor:
        return
    if not (override and actor.role == User.Role.ADMIN and reason.strip()):
        raise MarginFloorError(
            f"{new_price} is below the margin floor {floor}. "
            "An admin can override it by giving a reason."
        )


@transaction.atomic
def propose_price_change(
    product: Product,
    new_price: Decimal,
    *,
    source: str,
    actor: User | None,
    reason: str = "",
    incident: PriceIncident | None = None,
    rule: RepricingRule | None = None,
) -> PriceChangeLog:
    """Queue a change for approval. Nothing is written to the product yet."""
    product = Product.objects.select_for_update().get(pk=product.pk)
    new_price = _money(new_price)
    if new_price <= 0:
        raise MarginFloorError("Price must be positive.")
    change = PriceChangeLog.objects.create(
        product=product,
        incident=incident,
        rule=rule,
        old_price=product.our_price,
        new_price=new_price,
        source=source,
        reason=reason[:300],
        requested_by=actor,
    )
    transaction.on_commit(partial(_notify_pending, change.pk))
    return change


def _notify_pending(change_id: UUID) -> None:
    from apps.integrations.tasks import notify_price_change_pending_task

    notify_price_change_pending_task(str(change_id))


@transaction.atomic
def approve_price_change(
    change: PriceChangeLog, *, actor: User, override: bool = False, reason: str = ""
) -> PriceChangeLog:
    """Apply a pending change to the product, enforcing the margin floor."""
    # WHY: Lock the product row so two approvals cannot both read the same old price.
    # ЧОМУ: Блокуємо рядок товару, щоб два підтвердження не прочитали одну стару ціну.
    change = PriceChangeLog.objects.select_for_update().get(pk=change.pk)
    if change.status != PriceChangeLog.Status.PENDING_APPROVAL:
        raise PriceChangeStateError(f"Change is already {change.status}.")
    product = Product.objects.select_for_update().get(pk=change.product_id)
    _guard_margin(
        product, change.new_price, override=override, reason=reason or change.reason, actor=actor
    )

    change.old_price = product.our_price
    product.our_price = change.new_price
    product.save(update_fields=["our_price", "updated_at"])
    change.status = PriceChangeLog.Status.APPLIED
    change.decided_by = actor
    change.decided_at = timezone.now()
    change.margin_override = override
    if reason:
        change.reason = reason[:300]
    change.save()
    record_audit(
        "price.applied",
        actor=actor,
        target=change,
        metadata={"sku": product.sku, "old": str(change.old_price), "new": str(change.new_price)},
    )
    transaction.on_commit(partial(_announce_price_change, change.pk))
    return change


@transaction.atomic
def reject_price_change(change: PriceChangeLog, *, actor: User, reason: str = "") -> PriceChangeLog:
    change = PriceChangeLog.objects.select_for_update().get(pk=change.pk)
    if change.status != PriceChangeLog.Status.PENDING_APPROVAL:
        raise PriceChangeStateError(f"Change is already {change.status}.")
    change.status = PriceChangeLog.Status.REJECTED
    change.decided_by = actor
    change.decided_at = timezone.now()
    if reason:
        change.reason = reason[:300]
    change.save()
    record_audit("price.rejected", actor=actor, target=change)
    return change


@transaction.atomic
def rollback_price_change(change: PriceChangeLog, *, actor: User) -> PriceChangeLog:
    """Restore the price from before `change`, but only if nothing newer was applied."""
    change = PriceChangeLog.objects.select_for_update().get(pk=change.pk)
    if change.status != PriceChangeLog.Status.APPLIED:
        raise PriceChangeStateError("Only applied changes can be rolled back.")
    product = Product.objects.select_for_update().get(pk=change.product_id)
    if product.our_price != change.new_price:
        raise PriceChangeStateError("The price was changed again after this entry.")
    product.our_price = change.old_price
    product.save(update_fields=["our_price", "updated_at"])
    change.status = PriceChangeLog.Status.ROLLED_BACK
    change.decided_by = actor
    change.decided_at = timezone.now()
    change.save()
    record_audit("price.rolled_back", actor=actor, target=change)
    transaction.on_commit(partial(_announce_price_change, change.pk))
    return change


def _announce_price_change(change_id: UUID) -> None:
    from apps.integrations.services.webhook_service import dispatch_webhook_event

    change = PriceChangeLog.objects.select_related("product").get(pk=change_id)
    dispatch_webhook_event(
        "product.price_changed",
        {
            "sku": change.product.sku,
            "old_price": str(change.old_price),
            "new_price": str(change.new_price),
            "status": change.status,
            "source": change.source,
        },
    )


# --- rules -------------------------------------------------------------------------


@dataclass(frozen=True)
class RulePreview:
    sku: str
    title: str
    current_price: Decimal
    target_price: Decimal | None
    floor_price: Decimal
    cheapest_competitor: Decimal | None
    note: str

    @property
    def changes(self) -> bool:
        return self.target_price is not None and self.target_price != self.current_price


def rule_products(rule: RepricingRule) -> QuerySet[Product]:
    queryset = Product.objects.all()
    if rule.sku:
        queryset = queryset.filter(sku=rule.sku)
    if rule.category:
        queryset = queryset.filter(category=rule.category)
    return queryset


def evaluate_rule(rule: RepricingRule, product: Product) -> RulePreview:
    """Compute where the rule would move `product`; never writes anything."""
    floor = compute_min_safe_price(product.cost_price, product.min_margin_pct)
    cheapest = cheapest_competitor_price(product)
    target: Decimal | None = None
    note = ""

    if rule.strategy == RepricingRule.Strategy.STAY_ABOVE_FLOOR:
        target = _money(floor * (1 + rule.value / 100))
    elif cheapest is None:
        note = "No competitor price available."
    elif rule.strategy == RepricingRule.Strategy.MATCH_LOWEST:
        target = cheapest
    else:
        target = _money(cheapest * (1 - rule.value / 100))

    if target is not None:
        if target < floor:
            target, note = floor, "Raised to the margin floor."
        if rule.ceiling_price is not None and target > rule.ceiling_price:
            target, note = rule.ceiling_price, "Capped at the rule ceiling."
    return RulePreview(product.sku, product.title, product.our_price, target, floor, cheapest, note)


def preview_rule(rule: RepricingRule) -> list[RulePreview]:
    return [evaluate_rule(rule, product) for product in rule_products(rule)]


@transaction.atomic
def run_rule(rule: RepricingRule, *, actor: User) -> list[PriceChangeLog]:
    """Create a pending change for every product the rule would move (skipping open duplicates)."""
    created: list[PriceChangeLog] = []
    for product in rule_products(rule):
        preview = evaluate_rule(rule, product)
        if not preview.changes or preview.target_price is None:
            continue
        already_pending = PriceChangeLog.objects.filter(
            Q(product=product, status=PriceChangeLog.Status.PENDING_APPROVAL)
        ).exists()
        if already_pending:
            continue
        created.append(
            propose_price_change(
                product,
                preview.target_price,
                source=PriceChangeLog.Source.RULE,
                actor=actor,
                reason=f"Rule: {rule.name}",
                rule=rule,
            )
        )
    return created
