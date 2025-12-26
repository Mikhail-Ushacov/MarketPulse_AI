"""Idempotent seed command creating demo users, sandbox items, catalog & price history."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing, PriceSnapshot, Product
from apps.crm.models import IncidentNote, PriceIncident
from apps.sandbox.models import SandboxProduct
from apps.scrapers.models import ScraperProfile
from apps.scrapers.services import sync_yaml_configs_from_disk

SEED_SANDBOX_PRODUCTS: list[dict[str, Any]] = [
    {
        "slug": "keychron-k2-pro",
        "sku": "KB-K2PRO-01",
        "title": "Keychron K2 Pro QMK/VIA Wireless Mechanical Keyboard",
        "category": "Peripherals",
        "price": Decimal("4290.00"),
        "old_price": Decimal("4590.00"),
        "our_price": Decimal("4490.00"),
        "cost_price": Decimal("3100.00"),
        "in_stock": True,
        "rating": Decimal("4.80"),
        "render_mode": SandboxProduct.RenderMode.SSR,
        "reviews_json": [
            {"author": "Oleh M.", "rating": 5, "text": "Great PBT keycaps and solid Bluetooth."},
            {
                "author": "Iryna K.",
                "rating": 3,
                "text": "Delivery took 4 days, box was slightly dented.",
            },
        ],
    },
    {
        "slug": "logitech-mx-master-3s",
        "sku": "MS-MX3S-02",
        "title": "Logitech MX Master 3S Performance Wireless Mouse",
        "category": "Peripherals",
        "price": Decimal("3890.00"),
        "old_price": None,
        "our_price": Decimal("3990.00"),
        "cost_price": Decimal("2850.00"),
        "in_stock": True,
        "rating": Decimal("4.90"),
        "render_mode": SandboxProduct.RenderMode.SPA,
        "reviews_json": [
            {"author": "Taras V.", "rating": 5, "text": "Quiet clicks and MagSpeed scroll wheel."},
            {
                "author": "Maksym D.",
                "rating": 2,
                "text": "Rubber coating wears faster than expected.",
            },
        ],
    },
    {
        "slug": "dell-ultrasharp-u2723qe",
        "sku": "MN-U2723-03",
        "title": "Dell UltraSharp 27 4K USB-C Hub Monitor U2723QE",
        "category": "Monitors",
        "price": Decimal("23490.00"),
        "old_price": Decimal("24990.00"),
        "our_price": Decimal("24200.00"),
        "cost_price": Decimal("19400.00"),
        "in_stock": True,
        "rating": Decimal("4.70"),
        "render_mode": SandboxProduct.RenderMode.SSR,
        "reviews_json": [
            {
                "author": "Andriy S.",
                "rating": 5,
                "text": "IPS Black contrast is noticeably deeper.",
            },
        ],
    },
    {
        "slug": "sony-wh-1000xm5",
        "sku": "AU-XM5-04",
        "title": "Sony WH-1000XM5 Wireless Noise Cancelling Headphones",
        "category": "Audio",
        "price": Decimal("13990.00"),
        "old_price": Decimal("14990.00"),
        "our_price": Decimal("14490.00"),
        "cost_price": Decimal("11200.00"),
        "in_stock": False,
        "rating": Decimal("4.60"),
        "render_mode": SandboxProduct.RenderMode.SPA,
        "reviews_json": [
            {
                "author": "Kateryna L.",
                "rating": 4,
                "text": "ANC is top-tier, hinge feels slightly thin.",
            },
        ],
    },
    {
        "slug": "samsung-990-pro-2tb",
        "sku": "ST-990P-05",
        "title": "Samsung 990 PRO 2TB PCIe 4.0 NVMe M.2 SSD",
        "category": "Storage",
        "price": Decimal("7490.00"),
        "old_price": None,
        "our_price": Decimal("7350.00"),
        "cost_price": Decimal("5600.00"),
        "in_stock": True,
        "rating": Decimal("4.95"),
        "render_mode": SandboxProduct.RenderMode.SSR,
        "reviews_json": [],
    },
    {
        "slug": "anker-737-powerbank",
        "sku": "PW-A737-06",
        "title": "Anker 737 Power Bank 24000mAh 140W GaNPrime",
        "category": "Power",
        "price": Decimal("4890.00"),
        "old_price": Decimal("5290.00"),
        "our_price": Decimal("5150.00"),
        "cost_price": Decimal("3700.00"),
        "in_stock": True,
        "rating": Decimal("4.85"),
        "render_mode": SandboxProduct.RenderMode.SSR,
        "reviews_json": [
            {
                "author": "Dmytro R.",
                "rating": 5,
                "text": "Charges MacBook Pro at full 140W without issues.",
            },
        ],
    },
]


class Command(BaseCommand):
    """Populate initial RBAC accounts, DemoShop sandbox, YAML profiles, and price history."""

    help = "Create demo data across accounts, sandbox, catalog, and scraper profiles."

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        admin_user, _ = User.objects.get_or_create(
            username="admin",
            defaults={
                "email": "admin@marketpulse.local",
                "role": User.Role.ADMIN,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if not admin_user.password:
            admin_user.set_password("admin12345")
            admin_user.save()

        op_user, _ = User.objects.get_or_create(
            username="operator",
            defaults={
                "email": "operator@marketpulse.local",
                "role": User.Role.OPERATOR,
                "is_staff": False,
            },
        )
        if not op_user.password:
            op_user.set_password("operator12345")
            op_user.save()

        profiles = {p.slug: p for p in sync_yaml_configs_from_disk()}
        ssr_profile = profiles["demoshop-ssr"]
        spa_profile = profiles["demoshop-spa"]
        base_url = str(getattr(settings, "SANDBOX_BASE_URL", "http://127.0.0.1:8000"))

        now = timezone.now()
        created_snapshots = 0

        for item in SEED_SANDBOX_PRODUCTS:
            sandbox_fields = {
                k: v for k, v in item.items() if k not in {"our_price", "cost_price"}
            }
            sandbox_obj, _ = SandboxProduct.objects.update_or_create(
                slug=item["slug"],
                defaults=sandbox_fields,
            )

            product, _ = Product.objects.update_or_create(
                sku=item["sku"],
                defaults={
                    "title": item["title"],
                    "category": item["category"],
                    "our_price": item["our_price"],
                    "cost_price": item["cost_price"],
                    "currency": "UAH",
                },
            )

            is_spa = sandbox_obj.render_mode == SandboxProduct.RenderMode.SPA
            target_profile: ScraperProfile = spa_profile if is_spa else ssr_profile
            path_segment = "spa" if is_spa else "ssr"
            listing_url = f"{base_url}/sandbox/shop/{path_segment}/product/{sandbox_obj.slug}/"

            listing, _ = CompetitorListing.objects.get_or_create(
                product=product,
                competitor=target_profile.competitor,
                url=listing_url,
                defaults={
                    "scraper_profile": target_profile,
                    "external_id": sandbox_obj.sku,
                    "last_price": sandbox_obj.price,
                    "last_in_stock": sandbox_obj.in_stock,
                    "last_checked_at": now,
                },
            )

            if not listing.snapshots.exists():
                base_price = item["old_price"] or item["price"]
                for days_ago in range(13, -1, -1):
                    step_price = (
                        sandbox_obj.price
                        if days_ago == 0
                        else base_price - Decimal(str((13 - days_ago) * 15))
                    )
                    PriceSnapshot.objects.create(
                        listing=listing,
                        price=max(step_price, sandbox_obj.price),
                        in_stock=sandbox_obj.in_stock if days_ago == 0 else True,
                        rating=sandbox_obj.rating,
                        reviews_count=len(sandbox_obj.reviews_json),
                        raw_reviews_sample=sandbox_obj.reviews_json,
                        scraped_at=now - timedelta(days=days_ago),
                    )
                    created_snapshots += 1

        if not PriceIncident.objects.exists():
            first_listing = CompetitorListing.objects.filter(product__sku="MN-U2723-03").first()
            if first_listing and first_listing.snapshots.exists():
                inc1 = PriceIncident.objects.create(
                    listing=first_listing,
                    trigger_snapshot=first_listing.snapshots.first(),
                    incident_type=PriceIncident.IncidentType.PRICE_DROP,
                    status=PriceIncident.Status.NEW,
                    severity=PriceIncident.Severity.HIGH,
                    title="MN-U2723-03: Competitor undercut to 23490.00 UAH",
                    summary="Demoshop dropped price from 24990.00 to 23490.00 UAH (-6.0%).",
                    price_delta_pct=Decimal("-6.00"),
                    competitor_price=Decimal("23490.00"),
                    our_price_at_trigger=first_listing.product.our_price,
                )
                IncidentNote.objects.create(
                    incident=inc1,
                    note_type=IncidentNote.NoteType.STATUS_CHANGE,
                    body="Auto-detected by initial market baseline.",
                )

            oos_listing = CompetitorListing.objects.filter(product__sku="AU-XM5-04").first()
            if oos_listing and oos_listing.snapshots.exists():
                PriceIncident.objects.create(
                    listing=oos_listing,
                    trigger_snapshot=oos_listing.snapshots.first(),
                    incident_type=PriceIncident.IncidentType.OUT_OF_STOCK,
                    status=PriceIncident.Status.INVESTIGATING,
                    severity=PriceIncident.Severity.MEDIUM,
                    assigned_to=op_user,
                    title="AU-XM5-04: Competitor out of stock at Demoshop",
                    summary="Demoshop listing is out of stock; evaluate holding margin.",
                    competitor_price=Decimal("13990.00"),
                    our_price_at_trigger=oos_listing.product.our_price,
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: profiles={len(profiles)}, "
                f"products={Product.objects.count()}, "
                f"listings={CompetitorListing.objects.count()}, "
                f"incidents={PriceIncident.objects.count()}, "
                f"snapshots_created={created_snapshots}"
            )
        )