"""Internal endpoints authenticated via X-Bot-Service-Token for aiogram 3.x."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import TelegramLinkToken, User
from apps.ai_advisor.services import compute_min_safe_price
from apps.catalog.models import CompetitorListing, PriceSnapshot, Product
from apps.common.permissions import BotServicePermission
from apps.crm.models import PriceChangeLog, PriceIncident
from apps.crm.repricing import approve_price_change, reject_price_change
from apps.crm.services import (
    OPEN_STATUSES,
    InvalidIncidentTransitionError,
    transition_incident,
)
from apps.scrapers.models import ScrapeRun
from apps.scrapers.tasks import run_listing_scrape_task


class BotLinkInputSerializer(serializers.Serializer[dict[str, Any]]):
    code = serializers.CharField(min_length=4, max_length=12)
    telegram_chat_id = serializers.IntegerField()
    telegram_username = serializers.CharField(required=False, allow_blank=True, default="")


class BotIncidentTransitionInputSerializer(serializers.Serializer[dict[str, Any]]):
    telegram_chat_id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=PriceIncident.Status.choices)


def _get_linked_user(chat_id_raw: str | None) -> User | None:
    if not chat_id_raw or not chat_id_raw.lstrip("-").isdigit():
        return None
    return User.objects.filter(is_active=True, telegram_chat_id=int(chat_id_raw)).first()


class BotScrapeSkuInputSerializer(serializers.Serializer[dict[str, Any]]):
    telegram_chat_id = serializers.IntegerField()


class BotLinkAccountView(APIView):
    """Redeem a one-time `/link <code>` token and bind Telegram chat_id to a CRM User."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(request=BotLinkInputSerializer, responses={200: dict})
    def post(self, request: Request) -> Response:
        serializer = BotLinkInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        code = serializer.validated_data["code"].strip().upper()
        chat_id = int(serializer.validated_data["telegram_chat_id"])
        tg_username = serializer.validated_data.get("telegram_username", "")

        token_obj = TelegramLinkToken.objects.select_related("user").filter(code=code).first()
        if token_obj is None or not token_obj.is_valid():
            return Response(
                {"detail": "Invalid or expired link code."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Detach chat_id if previously linked to another account
        User.objects.filter(telegram_chat_id=chat_id).exclude(id=token_obj.user_id).update(
            telegram_chat_id=None,
            telegram_username="",
        )
        token_obj.user.telegram_chat_id = chat_id
        token_obj.user.telegram_username = tg_username
        token_obj.user.save(update_fields=["telegram_chat_id", "telegram_username"])

        token_obj.used_at = timezone.now()
        token_obj.save(update_fields=["used_at", "updated_at"])

        return Response(
            {"username": token_obj.user.username, "role": token_obj.user.role},
            status=status.HTTP_200_OK,
        )


class BotSummaryView(APIView):
    """Return high-level monitoring status for `/status` command."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        user = _get_linked_user(request.query_params.get("telegram_chat_id"))
        if user is None:
            return Response(
                {"detail": "Telegram chat is not linked to a MarketPulse user."},
                status=status.HTTP_403_FORBIDDEN,
            )

        open_incidents = PriceIncident.objects.filter(status__in=OPEN_STATUSES).count()
        active_listings = CompetitorListing.objects.filter(is_active=True).count()
        recent_runs = list(
            ScrapeRun.objects.select_related("profile")
            .order_by("-created_at")[:5]
            .values("profile__slug", "status", "duration_ms")
        )
        return Response(
            {
                "username": user.username,
                "role": user.role,
                "open_incidents": open_incidents,
                "active_listings": active_listings,
                "recent_runs": recent_runs,
            }
        )


class BotIncidentItemSerializer(serializers.Serializer[dict[str, Any]]):
    id = serializers.UUIDField()
    sku = serializers.CharField()
    severity = serializers.CharField()
    status = serializers.CharField()
    title = serializers.CharField()


class BotIncidentsListView(APIView):
    """Return up to 8 open CRM incidents for `/incidents` command."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(responses={200: BotIncidentItemSerializer(many=True)})
    def get(self, request: Request) -> Response:
        user = _get_linked_user(request.query_params.get("telegram_chat_id"))
        if user is None:
            return Response(
                {"detail": "Telegram chat is not linked."},
                status=status.HTTP_403_FORBIDDEN,
            )

        incidents = PriceIncident.objects.filter(status__in=OPEN_STATUSES).select_related(
            "listing__product",
            "listing__competitor",
        )[:8]
        items = [
            {
                "id": str(inc.id),
                "sku": inc.listing.product.sku,
                "severity": inc.severity,
                "status": inc.status,
                "title": inc.title,
            }
            for inc in incidents
        ]
        return Response(items)


class BotIncidentTransitionView(APIView):
    """Apply a CRM transition triggered via Telegram inline keyboard button."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(request=BotIncidentTransitionInputSerializer, responses={200: dict})
    def patch(self, request: Request, pk: str) -> Response:
        serializer = BotIncidentTransitionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        chat_id = str(serializer.validated_data["telegram_chat_id"])
        user = _get_linked_user(chat_id)
        if user is None:
            return Response({"detail": "Telegram chat is not linked."}, status=403)

        incident = get_object_or_404(PriceIncident, pk=pk)
        try:
            updated = transition_incident(
                incident,
                new_status=serializer.validated_data["status"],
                actor=user,
                comment="Updated via Telegram bot.",
            )
        except InvalidIncidentTransitionError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": str(updated.id), "status": updated.status})


class BotScrapeBySkuView(APIView):
    """Trigger immediate Huey scrape for all active listings matching `<sku>`."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(request=BotScrapeSkuInputSerializer, responses={202: dict})
    def post(self, request: Request, sku: str) -> Response:
        serializer = BotScrapeSkuInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        chat_id = serializer.validated_data["telegram_chat_id"]
        user = _get_linked_user(str(chat_id))
        if user is None:
            return Response({"detail": "Telegram chat is not linked."}, status=403)

        listings = list(
            CompetitorListing.objects.select_related("scraper_profile").filter(
                product__sku__iexact=sku.strip(),
                is_active=True,
            )
        )
        if not listings:
            return Response(
                {"detail": f"No active competitor listings found for SKU '{sku}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        run_ids: list[str] = []
        for listing in listings:
            run = ScrapeRun.objects.create(
                profile=listing.scraper_profile,
                listing=listing,
                triggered_by=ScrapeRun.TriggeredBy.BOT,
                status=ScrapeRun.Status.QUEUED,
            )
            run_listing_scrape_task(str(listing.id), str(run.id), ScrapeRun.TriggeredBy.BOT)
            run_ids.append(str(run.id))

        return Response(
            {"sku": sku.upper(), "queued_runs": len(run_ids), "run_ids": run_ids},
            status=status.HTTP_202_ACCEPTED,
        )


class BotPriceView(APIView):
    """Our price, margin and competitor prices for one SKU, for the `/price` command."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(responses={200: dict})
    def get(self, request: Request, sku: str) -> Response:
        if _get_linked_user(request.query_params.get("telegram_chat_id")) is None:
            return Response({"detail": "Telegram chat is not linked."}, status=403)
        product = Product.objects.filter(sku__iexact=sku.strip()).first()
        if product is None:
            return Response({"detail": f"Unknown SKU '{sku}'."}, status=status.HTTP_404_NOT_FOUND)

        floor = compute_min_safe_price(product.cost_price, product.min_margin_pct)
        margin = (product.our_price - product.cost_price) / product.our_price * 100
        listings = CompetitorListing.objects.filter(product=product, is_active=True).select_related(
            "competitor"
        )
        since = timezone.now() - timedelta(days=14)
        daily_lowest: dict[str, Decimal] = {}
        snapshots = (
            PriceSnapshot.objects.filter(listing__product=product, scraped_at__gte=since)
            .exclude(quarantine_state__in=["PENDING", "REJECTED"])
            .order_by("scraped_at")
        )
        for snap in snapshots:
            day = f"{snap.scraped_at:%Y-%m-%d}"
            daily_lowest[day] = min(daily_lowest.get(day, snap.price), snap.price)

        return Response(
            {
                "sku": product.sku,
                "title": product.title,
                "currency": product.currency,
                "our_price": str(product.our_price),
                "min_safe_price": str(floor),
                "margin_pct": f"{margin:.1f}",
                "competitors": [
                    {
                        "name": listing.competitor.name,
                        "price": str(listing.last_price) if listing.last_price else None,
                        "in_stock": listing.last_in_stock,
                    }
                    for listing in listings
                ],
                "history": [str(daily_lowest[day]) for day in sorted(daily_lowest)],
            }
        )


class BotPendingChangesView(APIView):
    """Price changes waiting for an admin decision, for `/repricing`."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(responses={200: dict})
    def get(self, request: Request) -> Response:
        if _get_linked_user(request.query_params.get("telegram_chat_id")) is None:
            return Response({"detail": "Telegram chat is not linked."}, status=403)
        pending = PriceChangeLog.objects.filter(
            status=PriceChangeLog.Status.PENDING_APPROVAL
        ).select_related("product")[:8]
        return Response(
            [
                {
                    "id": change.pk.hex,
                    "sku": change.product.sku,
                    "old_price": str(change.old_price),
                    "new_price": str(change.new_price),
                    "source": change.source,
                }
                for change in pending
            ]
        )


class BotPriceDecisionInputSerializer(serializers.Serializer[dict[str, Any]]):
    telegram_chat_id = serializers.IntegerField()
    decision = serializers.ChoiceField(choices=["approve", "reject"])


class BotPriceDecisionView(APIView):
    """Approve or reject a price change from an inline button. Admin-linked chats only."""

    authentication_classes = ()
    permission_classes = (BotServicePermission,)

    @extend_schema(request=BotPriceDecisionInputSerializer, responses={200: dict})
    def post(self, request: Request, change_id: str) -> Response:
        data = BotPriceDecisionInputSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = _get_linked_user(str(data.validated_data["telegram_chat_id"]))
        if user is None:
            return Response({"detail": "Telegram chat is not linked."}, status=403)
        if user.role != User.Role.ADMIN:
            return Response({"detail": "Only admins can decide price changes."}, status=403)

        change = get_object_or_404(PriceChangeLog, pk=change_id)
        if data.validated_data["decision"] == "approve":
            change = approve_price_change(change, actor=user, reason="Approved via Telegram")
        else:
            change = reject_price_change(change, actor=user, reason="Rejected via Telegram")
        return Response({"id": change.pk.hex, "status": change.status})
