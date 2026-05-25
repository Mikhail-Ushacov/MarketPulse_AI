"""Idempotent seed command creating demo users, sandbox items, catalog & price history."""

from __future__ import annotations

import random
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import CompetitorListing, PriceSnapshot, Product
from apps.crm.models import IncidentNote, PriceChangeLog, PriceIncident, RepricingRule
from apps.integrations.models import WebhookEndpoint
from apps.sandbox.models import SandboxProduct, Shop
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


# TechBazaar sells the same goods under its own product codes and Ukrainian titles, so
# listings can only be linked to our SKUs by title (see the fuzzy matcher), not by code.
TECHBAZAAR_PRODUCTS: list[dict[str, Any]] = [
    {
        "internal_sku": "KB-K2PRO-01",
        "sku": "TB-100231",
        "slug": "tb-keychron-k2-pro-hot-swap",
        "brand": "Keychron",
        "title": "Клавіатура бездротова Keychron K2 Pro (K2P-H1) Hot-Swap",
        "category": "Peripherals",
        "price": Decimal("4399.00"),
        "old_price": None,
        "rating": Decimal("4.70"),
        "reviews": [
            {"author": "Богдан", "rating": 5, "text": "Збірка якісна, перемикачі Gateron приємні."},
        ],
    },
    {
        "internal_sku": "MS-MX3S-02",
        "sku": "TB-100347",
        "slug": "tb-logitech-mx-master-3s-graphite",
        "brand": "Logitech",
        "title": "Миша Logitech MX Master 3S Graphite",
        "category": "Peripherals",
        "price": Decimal("3950.00"),
        "old_price": Decimal("4190.00"),
        "rating": Decimal("4.90"),
        "reviews": [
            {"author": "Софія", "rating": 5, "text": "Тихі кліки, зручна для довгої роботи."},
            {"author": "Роман", "rating": 4, "text": "Звик не одразу, але тепер без неї ніяк."},
        ],
    },
    {
        "internal_sku": "MN-U2723-03",
        "sku": "TB-205118",
        "slug": "tb-dell-ultrasharp-u2723qe",
        "brand": "Dell",
        "title": 'Монітор Dell UltraSharp 27" U2723QE 4K IPS Black',
        "category": "Monitors",
        "price": Decimal("23890.00"),
        "old_price": None,
        "rating": Decimal("4.80"),
        "reviews": [],
    },
    {
        "internal_sku": "AU-XM5-04",
        "sku": "TB-310442",
        "slug": "tb-sony-wh-1000xm5-black",
        "brand": "Sony",
        "title": "Навушники Sony WH-1000XM5 Black",
        "category": "Audio",
        "price": Decimal("14290.00"),
        "old_price": None,
        "rating": Decimal("4.60"),
        "reviews": [
            {"author": "Ірина", "rating": 3, "text": "Шумозаглушення чудове, але тисне на вуха."},
            {"author": "Олексій", "rating": 2, "text": "Через місяць скрипить шарнір."},
        ],
    },
    {
        "internal_sku": "ST-990P-05",
        "sku": "TB-412907",
        "slug": "tb-samsung-990-pro-2tb",
        "brand": "Samsung",
        "title": "SSD Samsung 990 PRO 2TB M.2 NVMe PCIe 4.0",
        "category": "Storage",
        "price": Decimal("7390.00"),
        "old_price": Decimal("7790.00"),
        "rating": Decimal("4.95"),
        "reviews": [],
    },
    {
        "internal_sku": "PW-A737-06",
        "sku": "TB-520016",
        "slug": "tb-anker-737-powerbank-24000",
        "brand": "Anker",
        "title": "Павербанк Anker 737 24000 mAh 140 Вт (A1257)",
        "category": "Power",
        "price": Decimal("5090.00"),
        "old_price": None,
        "rating": Decimal("4.80"),
        "reviews": [
            {"author": "Тетяна", "rating": 5, "text": "Заряджає ноутбук і телефон одночасно."},
        ],
    },
    # Not in our catalog: gives the discovery crawler something it cannot match by SKU.
    {
        "internal_sku": None,
        "sku": "TB-610553",
        "slug": "tb-logitech-mx-keys-s-graphite",
        "brand": "Logitech",
        "title": "Клавіатура Logitech MX Keys S Graphite",
        "category": "Peripherals",
        "price": Decimal("5190.00"),
        "old_price": None,
        "rating": Decimal("4.80"),
        "reviews": [],
    },
    {
        "internal_sku": None,
        "sku": "TB-720871",
        "slug": "tb-logitech-brio-4k",
        "brand": "Logitech",
        "title": "Веб-камера Logitech Brio 4K Ultra HD",
        "category": "Peripherals",
        "price": Decimal("6890.00"),
        "old_price": None,
        "rating": Decimal("4.40"),
        "reviews": [],
    },
]


def price_history(key: str, current: Decimal, days: int = 30) -> list[Decimal]:
    """Deterministic daily prices ending at `current`: a gentle random walk in 10-UAH steps."""
    rng = random.Random(key)
    walk = [current]
    for _ in range(days):
        drift = Decimal(str(rng.gauss(0, 0.007)))
        walk.append(walk[-1] * (Decimal("1") + drift))
    # Oldest first, snapped to retail-looking prices; today's value is kept exact.
    snapped = [(price / 10).quantize(Decimal("1")) * 10 for price in reversed(walk[1:])]
    return [*snapped, current]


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
        tb_profile = profiles["techbazaar-jsonld"]
        base_url = str(getattr(settings, "SANDBOX_BASE_URL", "http://127.0.0.1:8000"))

        now = timezone.now()
        created_snapshots = 0

        for item in SEED_SANDBOX_PRODUCTS:
            sandbox_fields = {k: v for k, v in item.items() if k not in {"our_price", "cost_price"}}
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
                    "last_old_price": sandbox_obj.old_price,
                    "last_in_stock": sandbox_obj.in_stock,
                    "last_checked_at": now,
                },
            )

            if not listing.snapshots.exists():
                series = price_history(f"demoshop:{sandbox_obj.sku}", sandbox_obj.price)
                created_snapshots += self._create_history(listing, sandbox_obj, series, now)

        for entry in TECHBAZAAR_PRODUCTS:
            tb_fields = {
                "shop": Shop.TECHBAZAAR,
                "sku": entry["sku"],
                "brand": entry["brand"],
                "title": entry["title"],
                "category": entry["category"],
                "price": entry["price"],
                "old_price": entry["old_price"],
                "rating": entry["rating"],
                "reviews_json": entry["reviews"],
                "render_mode": SandboxProduct.RenderMode.SSR,
            }
            tb_obj, _ = SandboxProduct.objects.update_or_create(
                slug=entry["slug"], defaults=tb_fields
            )
            if entry["internal_sku"] is None:
                continue

            product = Product.objects.get(sku=entry["internal_sku"])
            listing, _ = CompetitorListing.objects.get_or_create(
                product=product,
                competitor=tb_profile.competitor,
                url=f"{base_url}/sandbox/techbazaar/p/{tb_obj.slug}/",
                defaults={
                    "scraper_profile": tb_profile,
                    "external_id": tb_obj.sku,
                    "last_price": tb_obj.price,
                    "last_old_price": tb_obj.old_price,
                    "last_in_stock": tb_obj.in_stock,
                    "last_checked_at": now,
                },
            )
            if not listing.snapshots.exists():
                series = price_history(f"techbazaar:{tb_obj.sku}", tb_obj.price)
                created_snapshots += self._create_history(listing, tb_obj, series, now)

        sink_id = uuid.uuid5(uuid.NAMESPACE_URL, "marketpulse:local-webhook-sink")
        WebhookEndpoint.objects.update_or_create(
            id=sink_id,
            defaults={
                "name": "Local webhook sink",
                "target_url": f"{base_url}/sandbox/webhook-sink/{sink_id}/",
                "subscribed_events": ["*"],
                "is_active": True,
            },
        )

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

        self._seed_repricing(op_user)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete: profiles={len(profiles)}, "
                f"products={Product.objects.count()}, "
                f"listings={CompetitorListing.objects.count()}, "
                f"incidents={PriceIncident.objects.count()}, "
                f"snapshots_created={created_snapshots}"
            )
        )

    @staticmethod
    def _seed_repricing(operator: User) -> None:
        RepricingRule.objects.get_or_create(
            name="Undercut the cheapest by 1%",
            defaults={"strategy": RepricingRule.Strategy.BEAT_LOWEST_PCT, "value": Decimal("1")},
        )
        RepricingRule.objects.get_or_create(
            name="Peripherals: match the market",
            defaults={"strategy": RepricingRule.Strategy.MATCH_LOWEST, "category": "Peripherals"},
        )
        product = Product.objects.filter(sku="MN-U2723-03").first()
        if product and not PriceChangeLog.objects.exists():
            PriceChangeLog.objects.create(
                product=product,
                old_price=product.our_price,
                new_price=Decimal("23490.00"),
                source=PriceChangeLog.Source.AI,
                reason="Match the Demoshop price after the drop",
                requested_by=operator,
            )

    @staticmethod
    def _create_history(
        listing: CompetitorListing,
        source: SandboxProduct,
        series: list[Decimal],
        now: Any,
    ) -> int:
        """Persist one snapshot per day; only today's snapshot reflects live stock state."""
        last_index = len(series) - 1
        PriceSnapshot.objects.bulk_create(
            [
                PriceSnapshot(
                    listing=listing,
                    price=price,
                    in_stock=source.in_stock if index == last_index else True,
                    rating=source.rating,
                    reviews_count=len(source.reviews_json),
                    raw_reviews_sample=source.reviews_json,
                    scraped_at=now - timedelta(days=last_index - index),
                )
                for index, price in enumerate(series)
            ]
        )
        return len(series)
