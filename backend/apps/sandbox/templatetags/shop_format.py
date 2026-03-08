"""Template filters imitating storefront price formatting."""

from __future__ import annotations

from decimal import Decimal

from django import template

register = template.Library()

NBSP = " "


@register.filter
def uah(value: Decimal | float | str) -> str:
    """Format as the Ukrainian retail style: `4 290,00 ₴` (non-breaking spaces)."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    whole, _, frac = f"{amount:,.2f}".partition(".")
    return f"{whole.replace(',', NBSP)},{frac}{NBSP}₴"
