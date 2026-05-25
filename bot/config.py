"""Configuration loader for standalone aiogram Telegram bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass(frozen=True)
class BotSettings:
    bot_token: str
    service_token: str
    api_base_url: str

    @classmethod
    def from_env(cls) -> BotSettings:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        service_token = os.environ.get("BOT_SERVICE_TOKEN", "").strip()
        api_base = os.environ.get("DJANGO_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
        if not token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is required to run the Telegram bot.")
        if not service_token:
            raise RuntimeError("BOT_SERVICE_TOKEN is required to authenticate with Django API.")
        return cls(bot_token=token, service_token=service_token, api_base_url=api_base)
