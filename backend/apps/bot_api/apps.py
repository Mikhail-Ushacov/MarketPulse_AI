"""Internal REST API consumed exclusively by the standalone aiogram bot."""

from django.apps import AppConfig


class BotApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.bot_api"
