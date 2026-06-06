"""Rebuild the public demo dataset (run nightly on portfolio deployments)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.catalog.models import Product
from apps.crm.models import PriceChangeLog, PriceIncident


class Command(BaseCommand):
    help = "Wipe catalog and CRM data, then seed the demo dataset again. Requires DEMO_MODE."

    def handle(self, *args: Any, **options: Any) -> None:
        # WHY: Refuse outside demo mode so a stray cron entry can never wipe real prices.
        # ЧОМУ: Поза демо-режимом команда відмовляється, щоб випадковий cron не стер реальні ціни.
        if not settings.DEMO_MODE:
            raise CommandError("reset_demo only runs when DEMO_MODE is enabled.")
        PriceChangeLog.objects.all().delete()
        PriceIncident.objects.all().delete()
        Product.objects.all().delete()
        call_command("seed_demo")
        self.stdout.write(self.style.SUCCESS("Demo data reset."))
