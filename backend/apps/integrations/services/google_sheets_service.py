"""Real Google Sheets export via gspread v6 + Service Account JSON."""

from __future__ import annotations

import time
from decimal import Decimal
from pathlib import Path
from typing import Any

import gspread
from django.conf import settings

from apps.catalog.models import CompetitorListing
from apps.integrations.exceptions import (
    IntegrationDeliveryError,
    IntegrationNotConfiguredError,
)
from apps.integrations.models import IntegrationDeliveryLog
from apps.integrations.services.common import log_delivery


def export_price_matrix_to_sheets() -> dict[str, Any]:
    """Export live SKU vs competitor pricing matrix to the configured Google Sheet."""
    sa_path = str(getattr(settings, "GOOGLE_SERVICE_ACCOUNT_JSON_PATH", "")).strip()
    sheet_id = str(getattr(settings, "GOOGLE_SHEETS_SPREADSHEET_ID", "")).strip()

    missing: list[str] = []
    if not sa_path:
        missing.append("GOOGLE_SERVICE_ACCOUNT_JSON_PATH")
    if not sheet_id:
        missing.append("GOOGLE_SHEETS_SPREADSHEET_ID")
    if missing:
        raise IntegrationNotConfiguredError("Google Sheets", missing)

    if not Path(sa_path).exists():
        raise IntegrationDeliveryError(
            f"Google service account file not found at '{sa_path}'."
        )

    listings = (
        CompetitorListing.objects.select_related("product", "competitor", "scraper_profile")
        .filter(is_active=True)
        .order_by("product__sku")
    )

    rows: list[list[str | float]] = [
        [
            "SKU",
            "Product",
            "Our Price",
            "Competitor",
            "Competitor Price",
            "Diff %",
            "In Stock",
            "Last Checked (UTC)",
        ]
    ]
    for item in listings:
        diff_pct = ""
        if item.last_price is not None and item.product.our_price > 0:
            pct = ((item.last_price - item.product.our_price) / item.product.our_price) * Decimal(
                "100"
            )
            diff_pct = f"{pct:.2f}%"
        rows.append(
            [
                item.product.sku,
                item.product.title,
                float(item.product.our_price),
                item.competitor.name,
                float(item.last_price) if item.last_price is not None else "",
                diff_pct,
                "YES" if item.last_in_stock else ("NO" if item.last_in_stock is False else "N/A"),
                item.last_checked_at.isoformat() if item.last_checked_at else "",
            ]
        )

    started = time.perf_counter()
    try:
        gc = gspread.service_account(filename=sa_path)
        spreadsheet = gc.open_by_key(sheet_id)
        worksheet = spreadsheet.sheet1
        worksheet.clear()
        # gspread v6 signature: values first, range_name second
        worksheet.update(rows, "A1")
        spreadsheet_url = spreadsheet.url
    except Exception as exc:
        latency = int((time.perf_counter() - started) * 1000)
        log_delivery(
            provider=IntegrationDeliveryLog.Provider.GOOGLE_SHEETS,
            event_name="export.google_sheets",
            target=sheet_id,
            status=IntegrationDeliveryLog.Status.FAILED,
            request_payload={"rows_count": len(rows) - 1},
            response_excerpt=str(exc),
            latency_ms=latency,
        )
        raise IntegrationDeliveryError(f"Google Sheets export failed: {exc}") from exc

    latency = int((time.perf_counter() - started) * 1000)
    log_delivery(
        provider=IntegrationDeliveryLog.Provider.GOOGLE_SHEETS,
        event_name="export.google_sheets",
        target=spreadsheet_url,
        status=IntegrationDeliveryLog.Status.DELIVERED,
        http_status=200,
        request_payload={"rows_exported": len(rows) - 1},
        response_excerpt=spreadsheet_url,
        latency_ms=latency,
    )
    return {"rows_exported": len(rows) - 1, "spreadsheet_url": spreadsheet_url}