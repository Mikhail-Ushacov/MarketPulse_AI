"""CLI utility to mutate DemoShop prices or break CSS selectors for live demos."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.sandbox.market import tick_market
from apps.sandbox.models import SandboxProduct, Shop


class Command(BaseCommand):
    """Mutate a SandboxProduct to simulate competitor price drops or layout drift."""

    help = "Simulate a competitor price drop, stock outage, or selector breakage in Sandbox."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--slug", help="SandboxProduct slug to mutate")
        parser.add_argument(
            "--tick",
            choices=[shop.value.lower() for shop in Shop],
            help="Advance a whole shop by one step of its own pricing strategy",
        )
        parser.add_argument("--seed", type=int, help="Seed for --tick, for reproducible runs")
        parser.add_argument(
            "--price-drop-pct",
            type=float,
            default=0.0,
            help="Percentage to reduce price by (e.g. 15)",
        )
        parser.add_argument(
            "--toggle-stock",
            action="store_true",
            help="Flip in_stock boolean",
        )
        parser.add_argument(
            "--break-selector",
            action="store_true",
            help="Switch HTML price class to simulate layout breakage",
        )
        parser.add_argument(
            "--restore-selector",
            action="store_true",
            help="Restore valid HTML price class",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["tick"]:
            moves = tick_market(options["tick"].upper(), seed=options["seed"])
            for move in moves:
                self.stdout.write(f"{move.sku}: {move.old} -> {move.new} ({move.note})")
            self.stdout.write(self.style.SUCCESS(f"{len(moves)} change(s) applied."))
            return

        slug: str | None = options["slug"]
        if not slug:
            raise CommandError("Pass --slug for a single product or --tick for a whole shop.")
        try:
            product = SandboxProduct.objects.get(slug=slug)
        except SandboxProduct.DoesNotExist as exc:
            raise CommandError(f"SandboxProduct with slug '{slug}' not found.") from exc

        drop_pct: float = options["price_drop_pct"]
        if drop_pct > 0:
            if drop_pct >= 90:
                raise CommandError("--price-drop-pct must be below 90.")
            product.old_price = product.price
            factor = Decimal(str(1.0 - (drop_pct / 100.0)))
            product.price = (product.price * factor).quantize(Decimal("0.01"))

        if options["toggle_stock"]:
            product.in_stock = not product.in_stock

        if options["break_selector"]:
            product.broken_selector_mode = True
        elif options["restore_selector"]:
            product.broken_selector_mode = False

        product.save()
        self.stdout.write(
            self.style.SUCCESS(
                f"Updated {product.slug}: price={product.price}, "
                f"in_stock={product.in_stock}, broken_selector={product.broken_selector_mode}"
            )
        )
