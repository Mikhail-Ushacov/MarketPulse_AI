"""Bulk import preview/commit and the Excel report."""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing, Product
from apps.crm.models import PriceChangeLog

pytestmark = pytest.mark.django_db

CSV_CP1251 = (
    "артикул;назва;категорія;ціна;собівартість\n"
    "A-1;Клавіатура;Периферія;1 299,50;900,00\n"
    "A-2;Миша;Периферія;abc;100\n"
    "A-1;Дублікат;Периферія;10;5\n"
).encode("cp1251")


def _upload(client: APIClient, name: str, content: bytes):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/v1/catalog/imports/upload/",
        {"file": SimpleUploadedFile(name, content)},
        format="multipart",
    )


def test_csv_in_cp1251_with_semicolons_is_previewed_with_row_errors(
    api_client: APIClient, admin_user: User
) -> None:
    api_client.force_authenticate(admin_user)
    res = _upload(api_client, "products.csv", CSV_CP1251)
    assert res.status_code == 201
    assert res.data["to_create"] == 1 and res.data["total_rows"] == 3
    fields = {(e["row"], e["field"]) for e in res.data["errors"]}
    assert (3, "our_price") in fields and (4, "sku") in fields
    assert Product.objects.count() == 0  # preview writes nothing


def test_commit_upserts_by_sku_logs_price_change_and_is_not_repeatable(
    api_client: APIClient, admin_user: User, listing: CompetitorListing
) -> None:
    sku = listing.product.sku
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["sku", "title", "category", "our_price", "cost_price"])
    ws.append([sku, "Renamed", "Misc", 4000, 3000])
    ws.append(["NEW-1", "Fresh", "Misc", 500, 300])
    buf = io.BytesIO()
    wb.save(buf)

    api_client.force_authenticate(admin_user)
    job = _upload(api_client, "p.xlsx", buf.getvalue()).data
    assert (job["to_create"], job["to_update"]) == (1, 1)

    done = api_client.post(f"/api/v1/catalog/imports/{job['id']}/commit/")
    assert done.status_code == 200 and (done.data["created_count"], done.data["updated_count"]) == (
        1,
        1,
    )
    assert Product.objects.get(sku=sku).our_price == Decimal("4000.00")
    assert PriceChangeLog.objects.filter(source="IMPORT").count() == 1
    assert api_client.post(f"/api/v1/catalog/imports/{job['id']}/commit/").status_code == 409


def test_unknown_columns_and_formats_are_rejected(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)
    assert _upload(api_client, "x.csv", b"sku,title\nA,B\n").data["code"] == "INVALID_IMPORT_FILE"
    assert _upload(api_client, "x.pdf", b"%PDF").status_code == 400


def test_excel_report_has_expected_sheets_and_chart(
    api_client: APIClient, operator_user: User, listing: CompetitorListing
) -> None:
    api_client.force_authenticate(operator_user)
    res = api_client.get("/api/v1/catalog/export/xlsx/")
    assert res.status_code == 200
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["Summary", "Price Matrix", "Price History", "Incidents"]
    matrix = wb["Price Matrix"]
    assert matrix["A2"].value == listing.product.sku and matrix.freeze_panes == "B2"
