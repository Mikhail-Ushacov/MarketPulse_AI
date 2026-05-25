"""Internal bot routes auto-mounted under /api/v1/bot/."""

from django.urls import path

from apps.bot_api.views import (
    BotIncidentsListView,
    BotIncidentTransitionView,
    BotLinkAccountView,
    BotPendingChangesView,
    BotPriceDecisionView,
    BotPriceView,
    BotScrapeBySkuView,
    BotSummaryView,
)

URL_PREFIX = "api/v1/bot/"

urlpatterns = [
    path("link/", BotLinkAccountView.as_view(), name="bot-link"),
    path("summary/", BotSummaryView.as_view(), name="bot-summary"),
    path("incidents/", BotIncidentsListView.as_view(), name="bot-incidents"),
    path(
        "incidents/<uuid:pk>/",
        BotIncidentTransitionView.as_view(),
        name="bot-incident-transition",
    ),
    path("price/<str:sku>/", BotPriceView.as_view(), name="bot-price"),
    path("repricing/", BotPendingChangesView.as_view(), name="bot-repricing"),
    path(
        "repricing/<uuid:change_id>/decide/",
        BotPriceDecisionView.as_view(),
        name="bot-repricing-decide",
    ),
    path("listings/<str:sku>/scrape/", BotScrapeBySkuView.as_view(), name="bot-scrape-sku"),
]
