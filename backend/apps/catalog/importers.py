"""Read product spreadsheets (.csv / .xlsx), validate every row and upsert by SKU."""

from __future__ import annotations

import csv
import io
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook
from pydantic import BaseModel, Field, ValidationError, field_validator

from apps.accounts.models import User
from apps.catalog.models import ImportJob, Product
from apps.common.exceptions import DomainError

MAX_ROWS = 5_000
TEMPLATE_HEADERS = (
    "sku",
    "title",
    "category",
    "our_price",
    "cost_price",
    "currency",
    "min_margin_pct",
)
_ALIASES = {
    "артикул": "sku", "назва": "title", "категорія": "category", "ціна": "our_price",
    "собівартість": "cost_price", "валюта": "currency", "мін. маржа": "min_margin_pct",
    "price": "our_price", "cost": "cost_price", "name": "title",
}  # fmt: skip


class ImportFileError(DomainError):
    status_code = 400
    code = "INVALID_IMPORT_FILE"
    title = "The uploaded file cannot be read"


class ImportStateError(DomainError):
    status_code = 409
    code = "IMPORT_ALREADY_COMMITTED"
    title = "This import was already committed"


class ProductRow(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=220)
    category: str = Field(min_length=1, max_length=80)
    our_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    cost_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="UAH", max_length=8)
    min_margin_pct: Decimal = Field(default=Decimal("10"), ge=0, le=100)

    @field_validator("our_price", "cost_price", "min_margin_pct", mode="before")
    @classmethod
    def accept_decimal_comma(cls, value: Any) -> Any:
        """Excel exports in a Ukrainian locale write `1 299,50`."""
        if isinstance(value, str):
            cleaned = value.replace(" ", "").replace(" ", "").replace(",", ".")
            try:
                return Decimal(cleaned)
            except InvalidOperation:
                return value
        return value

    @field_validator("sku", "title", "category", "currency", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


def _decode(content: bytes) -> str:
    # WHY: Excel on Windows saves "CSV" in cp1251 for Ukrainian locales; try UTF-8 first.
    # ЧОМУ: Excel у українській локалі зберігає CSV у cp1251; спершу пробуємо UTF-8.
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1251")


def _read_csv(content: bytes) -> list[list[Any]]:
    text = _decode(content)
    try:
        dialect = csv.Sniffer().sniff(text[:2048], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return [list(row) for row in csv.reader(io.StringIO(text), dialect)]


def _read_xlsx(content: bytes) -> list[list[Any]]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise ImportFileError("The file is not a valid .xlsx workbook.") from exc
    sheet = workbook.active
    if sheet is None:
        raise ImportFileError("The workbook has no sheets.")
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def read_table(filename: str, content: bytes) -> tuple[list[str], list[list[Any]]]:
    """Return normalised header names and the raw data rows."""
    lower = filename.lower()
    if lower.endswith(".csv"):
        table = _read_csv(content)
    elif lower.endswith(".xlsx"):
        table = _read_xlsx(content)
    else:
        raise ImportFileError("Only .csv and .xlsx files are supported.")
    table = [row for row in table if any(cell not in (None, "") for cell in row)]
    if not table:
        raise ImportFileError("The file is empty.")
    headers = [_ALIASES.get(str(h).strip().lower(), str(h).strip().lower()) for h in table[0]]
    missing = {"sku", "title", "category", "our_price", "cost_price"} - set(headers)
    if missing:
        raise ImportFileError(f"Missing columns: {', '.join(sorted(missing))}.")
    if len(table) - 1 > MAX_ROWS:
        raise ImportFileError(f"At most {MAX_ROWS} rows can be imported at once.")
    return headers, table[1:]


def build_preview(filename: str, content: bytes, *, actor: User) -> ImportJob:
    """Validate the whole file and store the result without touching the catalog."""
    headers, rows = read_table(filename, content)
    valid: list[dict[str, str]] = []
    errors: list[dict[str, Any]] = []
    seen: set[str] = set()

    for index, raw in enumerate(rows, start=2):  # row 1 is the header
        record = {h: ("" if v is None else str(v)) for h, v in zip(headers, raw, strict=False) if h}
        try:
            parsed = ProductRow.model_validate(
                {k: v for k, v in record.items() if v != "" or k in {"sku", "title", "category"}}
            )
        except ValidationError as exc:
            for err in exc.errors():
                errors.append(
                    {"row": index, "field": ".".join(map(str, err["loc"])), "message": err["msg"]}
                )
            continue
        if parsed.sku in seen:
            errors.append({"row": index, "field": "sku", "message": "Duplicate SKU in this file."})
            continue
        seen.add(parsed.sku)
        valid.append({k: str(v) for k, v in parsed.model_dump().items()})

    existing = set(Product.objects.filter(sku__in=seen).values_list("sku", flat=True))
    return ImportJob.objects.create(
        filename=filename[:200],
        total_rows=len(rows),
        valid_rows=valid,
        errors=errors,
        to_create=sum(1 for r in valid if r["sku"] not in existing),
        to_update=sum(1 for r in valid if r["sku"] in existing),
        created_by=actor,
    )


@transaction.atomic
def commit_import(job: ImportJob, *, actor: User) -> ImportJob:
    """Upsert the validated rows by SKU. Safe to call once; a second call is refused."""
    from apps.crm.models import PriceChangeLog

    job = ImportJob.objects.select_for_update().get(pk=job.pk)
    if job.status == ImportJob.Status.COMMITTED:
        raise ImportStateError()

    created = updated = 0
    for row in job.valid_rows:
        defaults = {k: v for k, v in row.items() if k != "sku"}
        product = Product.objects.select_for_update().filter(sku=row["sku"]).first()
        if product is None:
            Product.objects.create(sku=row["sku"], **defaults)
            created += 1
            continue
        old_price = product.our_price
        for field, value in defaults.items():
            setattr(product, field, value)
        product.save()
        updated += 1
        if product.our_price != old_price:
            PriceChangeLog.objects.create(
                product=product, old_price=old_price, new_price=product.our_price,
                source=PriceChangeLog.Source.IMPORT, status=PriceChangeLog.Status.APPLIED,
                reason=f"Import {job.filename}"[:300], requested_by=actor, decided_by=actor,
                decided_at=timezone.now(),
            )  # fmt: skip

    job.status = ImportJob.Status.COMMITTED
    job.created_count, job.updated_count = created, updated
    job.committed_at = timezone.now()
    job.save()
    return job


def template_csv() -> str:
    sample = ("KB-K2-PRO", "Keychron K2 Pro", "Peripherals", "4490.00", "3300.00", "UAH", "12")
    return "﻿" + ",".join(TEMPLATE_HEADERS) + "\n" + ",".join(sample) + "\n"
