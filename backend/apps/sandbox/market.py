"""Per-shop pricing behaviour used to move the simulated market between scrapes."""

from __future__ import annotations

import random
from dataclasses import dataclass
from decimal import Decimal

from apps.sandbox.models import SandboxProduct, Shop


@dataclass(frozen=True)
class PriceMove:
    sku: str
    old: Decimal
    new: Decimal
    note: str


def _snap(value: Decimal) -> Decimal:
    """Round to a retail-looking 10 UAH step."""
    return (value / 10).quantize(Decimal("1")) * 10


def _pct(rng: random.Random, low: float, high: float) -> Decimal:
    return Decimal(str(round(rng.uniform(low, high), 4)))


def _demoshop_tick(product: SandboxProduct, rng: random.Random) -> PriceMove | None:
    """DemoShop is an aggressive discounter: frequent undercuts, occasional rebounds."""
    roll = rng.random()
    if roll < 0.35:
        drop = _pct(rng, 0.03, 0.12)
        previous = product.price
        product.old_price = previous
        product.price = _snap(previous * (1 - drop))
        return PriceMove(product.sku, previous, product.price, f"undercut {drop:.1%}")
    if roll < 0.45:
        previous = product.price
        product.price = _snap(previous * Decimal("1.04"))
        product.old_price = None
        return PriceMove(product.sku, previous, product.price, "rebound +4%")
    return None


def _techbazaar_tick(product: SandboxProduct, rng: random.Random) -> PriceMove | None:
    """TechBazaar holds a steady premium: small drift plus short-lived promotions."""
    previous = product.price
    if product.old_price is not None:
        if rng.random() < 0.5:
            product.price, product.old_price = product.old_price, None
            return PriceMove(product.sku, previous, product.price, "promo ended")
        return None
    if rng.random() < 0.15:
        product.old_price = previous
        product.price = _snap(previous * (1 - _pct(rng, 0.05, 0.08)))
        return PriceMove(product.sku, previous, product.price, "promo started")
    drift = _pct(rng, -0.02, 0.02)
    new_price = _snap(previous * (1 + drift))
    if new_price == previous:
        return None
    product.price = new_price
    return PriceMove(product.sku, previous, new_price, f"drift {drift:+.1%}")


_STRATEGIES = {Shop.DEMOSHOP: _demoshop_tick, Shop.TECHBAZAAR: _techbazaar_tick}


def tick_market(shop: str, *, seed: int | None = None) -> list[PriceMove]:
    """Advance one step of the shop's strategy; also flips stock now and then."""
    rng = random.Random(seed)
    strategy = _STRATEGIES[Shop(shop)]
    moves: list[PriceMove] = []
    for product in SandboxProduct.objects.filter(shop=shop):
        move = strategy(product, rng)
        if rng.random() < 0.05:
            product.in_stock = not product.in_stock
            stock_state = "back in stock" if product.in_stock else "out of stock"
            moves.append(PriceMove(product.sku, product.price, product.price, stock_state))
        if move is not None:
            moves.append(move)
        product.save()
    return moves
