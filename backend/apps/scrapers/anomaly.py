"""Detect scrape results that are almost certainly parsing mistakes, not real price moves."""

from __future__ import annotations

import statistics
from decimal import Decimal

MIN_HISTORY = 8
WINDOW = 30


def quarantine_reason(price: Decimal, history: list[Decimal]) -> str:
    """Return why `price` should be held for review, or an empty string if it looks normal.

    With enough history a robust z-score (median/MAD) is combined with a minimum relative
    jump, so ordinary promotions pass. With little history only extreme ratios are held.
    """
    if not history or price <= 0:
        return ""
    values = [float(p) for p in history[:WINDOW]]
    median = statistics.median(values)
    if median <= 0:
        return ""
    current = float(price)
    relative = abs(current - median) / median

    if len(values) < MIN_HISTORY:
        ratio = current / median
        if ratio >= 3 or ratio <= 1 / 3:
            return f"{ratio:.1f}x the usual price ({median:.2f})"
        return ""

    mad = statistics.median(abs(v - median) for v in values)
    # 0.5% of the median stops a perfectly flat history from dividing by zero.
    sigma = max(1.4826 * mad, median * 0.005)
    z_score = abs(current - median) / sigma
    if relative >= 0.40 and z_score >= 6:
        return f"{relative:.0%} away from the 30-day median {median:.2f} (z={z_score:.0f})"
    return ""
