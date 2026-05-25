"""Styled Excel report: price matrix, price history chart, open incidents and a summary."""

from __future__ import annotations

import io
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Count
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from apps.catalog.models import Competitor, CompetitorListing, PriceSnapshot, Product
from apps.crm.models import PriceIncident
from apps.crm.services import OPEN_STATUSES

HEADER_FILL = PatternFill("solid", fgColor="1F2937")
HEADER_FONT = Font(bold=True, color="FFFFFF")
MONEY = '#,##0.00 "₴"'
HISTORY_DAYS = 30


def _style_header(sheet: Worksheet, row: int = 1) -> None:
    for cell in sheet[row]:
        cell.fill, cell.font = HEADER_FILL, HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.freeze_panes = f"B{row + 1}"


def _autosize(sheet: Worksheet) -> None:
    for column in sheet.columns:
        width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
        sheet.column_dimensions[get_column_letter(column[0].column or 1)].width = min(width + 3, 48)


def _price_matrix(wb: Workbook, products: list[Product], competitors: list[Competitor]) -> None:
    sheet = wb.active
    assert sheet is not None
    sheet.title = "Price Matrix"
    sheet.append(["SKU", "Product", "Our price", *[c.name for c in competitors], "Cheapest"])

    latest: dict[tuple[object, object], Decimal] = {
        (listing.product_id, listing.competitor_id): listing.last_price
        for listing in CompetitorListing.objects.filter(is_active=True, last_price__isnull=False)
        if listing.last_price is not None
    }
    first = 4
    last_col = 3 + len(competitors)
    for product in products:
        prices = [latest.get((product.pk, c.pk)) for c in competitors]
        cheapest = min((p for p in prices if p is not None), default=None)
        sheet.append([product.sku, product.title, product.our_price, *prices, cheapest])

    for row in sheet.iter_rows(min_row=2, min_col=3, max_col=last_col + 1):
        for cell in row:
            cell.number_format = MONEY
    if products and competitors:
        # Red: a competitor undercuts us. Green: we are the cheapest.
        span = f"{get_column_letter(first)}2:{get_column_letter(last_col)}{len(products) + 1}"
        sheet.conditional_formatting.add(
            span,
            FormulaRule(  # type: ignore[no-untyped-call]
                formula=[
                    f"AND(ISNUMBER({get_column_letter(first)}2),{get_column_letter(first)}2<$C2)"
                ],
                fill=PatternFill("solid", bgColor="FECACA"),
            ),
        )
        sheet.conditional_formatting.add(
            f"C2:C{len(products) + 1}",
            CellIsRule(  # type: ignore[no-untyped-call]
                operator="lessThanOrEqual",
                formula=[f"{get_column_letter(last_col + 1)}2"],
                fill=PatternFill("solid", bgColor="BBF7D0"),
            ),
        )
    _style_header(sheet)
    sheet.auto_filter.ref = sheet.dimensions
    _autosize(sheet)


def _history(wb: Workbook, products: list[Product]) -> None:
    sheet = wb.create_sheet("Price History")
    since = timezone.now() - timedelta(days=HISTORY_DAYS)
    by_day: dict[str, dict[str, Decimal]] = defaultdict(dict)
    skus = [p.sku for p in products[:5]]  # the chart stays readable with a handful of series
    snapshots = (
        PriceSnapshot.objects.filter(listing__product__sku__in=skus, scraped_at__gte=since)
        .exclude(quarantine_state__in=["PENDING", "REJECTED"])
        .select_related("listing__product")
        .order_by("scraped_at")
    )
    for snap in snapshots:
        day = f"{snap.scraped_at:%Y-%m-%d}"
        by_day[day][snap.listing.product.sku] = snap.price
    sheet.append(["Date", *skus])
    for day in sorted(by_day):
        sheet.append([day, *[by_day[day].get(sku) for sku in skus]])
    for row in sheet.iter_rows(min_row=2, min_col=2):
        for cell in row:
            cell.number_format = MONEY
    _style_header(sheet)
    _autosize(sheet)
    if len(by_day) >= 2 and skus:
        chart = LineChart()
        chart.title = f"Latest observed competitor price, last {HISTORY_DAYS} days"
        chart.height, chart.width = 9, 22
        data = Reference(
            sheet, min_col=2, max_col=1 + len(skus), min_row=1, max_row=len(by_day) + 1
        )
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=len(by_day) + 1))
        sheet.add_chart(chart, f"{get_column_letter(len(skus) + 3)}2")


def _incidents(wb: Workbook) -> None:
    sheet = wb.create_sheet("Incidents")
    sheet.append(["Created", "Severity", "Type", "Status", "SKU", "Competitor", "Title"])
    for inc in PriceIncident.objects.select_related("listing__product", "listing__competitor")[
        :1000
    ]:
        sheet.append([
            inc.created_at.replace(tzinfo=None), inc.severity, inc.incident_type, inc.status,
            inc.listing.product.sku, inc.listing.competitor.name, inc.title,
        ])  # fmt: skip
    for cell in sheet["A"][1:]:
        cell.number_format = "yyyy-mm-dd hh:mm"
    _style_header(sheet)
    sheet.auto_filter.ref = sheet.dimensions
    _autosize(sheet)


def _summary(wb: Workbook, products: list[Product]) -> None:
    sheet = wb.create_sheet("Summary", 0)
    open_by_severity = dict(
        PriceIncident.objects.filter(status__in=OPEN_STATUSES)
        .values_list("severity")
        .annotate(n=Count("id"))
    )
    sheet.append(["MarketPulse report", f"{timezone.now():%Y-%m-%d %H:%M} UTC"])
    sheet.append([])
    rows = [
        ("Products tracked", len(products)),
        ("Active competitor listings", CompetitorListing.objects.filter(is_active=True).count()),
        ("Open incidents", sum(open_by_severity.values())),
        *[(f"  {sev.title()}", n) for sev, n in sorted(open_by_severity.items())],
    ]
    for label, value in rows:
        sheet.append([label, value])
    sheet["A1"].font = Font(bold=True, size=14)
    sheet.column_dimensions["A"].width = 30
    sheet.column_dimensions["B"].width = 22


def build_report() -> bytes:
    products = list(Product.objects.order_by("sku"))
    competitors = list(Competitor.objects.filter(is_active=True))
    wb = Workbook()
    _price_matrix(wb, products, competitors)
    _history(wb, products)
    _incidents(wb)
    _summary(wb, products)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
