"""Entrypoint starting aiogram 3.x long polling against Django internal Bot API."""

from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.api_client import MarketPulseBotClient
from bot.config import BotSettings
from bot.handlers.commands import router


async def run_bot() -> None:
    settings = BotSettings.from_env()
    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    api_client = MarketPulseBotClient(settings.api_base_url, settings.service_token)
    dp = Dispatcher()
    dp["api_client"] = api_client
    dp.include_router(router)

    logging.info("Starting MarketPulse Telegram Bot polling...")
    await dp.start_polling(bot)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_bot())


if __name__ == "__main__":
    main()
