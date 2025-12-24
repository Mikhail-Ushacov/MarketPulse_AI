"""aiogram 3.x command and inline-callback handlers for MarketPulse operators."""

from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.api_client import BotApiError, MarketPulseBotClient

router = Router(name="marketpulse_commands")


@router.message(CommandStart())
async def handle_start(message: Message) -> None:
    await message.answer(
        "<b>MarketPulse AI Operations Bot</b>\n\n"
        "1. Generate a link code in CRM Profile.\n"
        "2. Run <code>/link YOUR_CODE</code> here.\n\n"
        "<b>Commands:</b>\n"
        "/status — Open incidents & scraper health\n"
        "/incidents — Triage open CRM incidents\n"
        "/check &lt;SKU&gt; — Enqueue immediate scrape"
    )


@router.message(Command("link"))
async def handle_link(
    message: Message,
    command: CommandObject,
    api_client: MarketPulseBotClient,
) -> None:
    if not command.args:
        await message.answer("Usage: <code>/link ABC12345</code>")
        return
    if message.from_user is None:
        return
    try:
        res = await api_client.link_account(
            code=command.args.strip(),
            chat_id=message.chat.id,
            username=message.from_user.username or "",
        )
        await message.answer(
            f"Linked to CRM account <b>{html.escape(str(res['username']))}</b> "
            f"({html.escape(str(res['role']))})."
        )
    except BotApiError as exc:
        await message.answer(f"Link failed: {html.escape(exc.detail)}")


@router.message(Command("status"))
async def handle_status(message: Message, api_client: MarketPulseBotClient) -> None:
    try:
        data = await api_client.get_summary(message.chat.id)
    except BotApiError as exc:
        await message.answer(f"Error: {html.escape(exc.detail)}")
        return

    runs_lines = [
        f"• <code>{html.escape(str(r['profile__slug']))}</code>: {r['status']} "
        f"({r['duration_ms'] or 0} ms)"
        for r in data.get("recent_runs", [])
    ]
    runs_block = "\n".join(runs_lines) or "No recent runs yet."
    await message.answer(
        f"<b>System Status</b> ({html.escape(str(data['username']))})\n"
        f"Open incidents: <b>{data['open_incidents']}</b>\n"
        f"Active listings: <b>{data['active_listings']}</b>\n\n"
        f"<b>Recent Scrapes:</b>\n{runs_block}"
    )


@router.message(Command("incidents"))
async def handle_incidents(message: Message, api_client: MarketPulseBotClient) -> None:
    try:
        items = await api_client.list_open_incidents(message.chat.id)
    except BotApiError as exc:
        await message.answer(f"Error: {html.escape(exc.detail)}")
        return

    if not items:
        await message.answer("No open CRM incidents right now.")
        return

    for inc in items:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Investigate",
                        callback_data=f"inc:{inc['id']}:INVESTIGATING",
                    ),
                    InlineKeyboardButton(
                        text="Action Taken",
                        callback_data=f"inc:{inc['id']}:ACTION_TAKEN",
                    ),
                    InlineKeyboardButton(
                        text="Dismiss",
                        callback_data=f"inc:{inc['id']}:DISMISSED",
                    ),
                ]
            ]
        )
        await message.answer(
            f"<b>[{html.escape(str(inc['severity']))}] {html.escape(str(inc['sku']))}</b>\n"
            f"{html.escape(str(inc['title']))}\n"
            f"Status: <code>{html.escape(str(inc['status']))}</code>",
            reply_markup=kb,
        )


@router.callback_query(F.data.startswith("inc:"))
async def handle_incident_callback(
    callback: CallbackQuery,
    api_client: MarketPulseBotClient,
) -> None:
    if callback.data is None or callback.message is None:
        return
    parts = callback.data.split(":", maxsplit=2)
    if len(parts) != 3:
        await callback.answer("Invalid callback payload.")
        return

    _, incident_id, new_status = parts
    try:
        res = await api_client.transition_incident(
            incident_id=incident_id,
            chat_id=callback.message.chat.id,
            new_status=new_status,
        )
        await callback.answer(f"Updated to {res['status']}")
        if isinstance(callback.message, Message):
            await callback.message.edit_reply_markup(reply_markup=None)
    except BotApiError as exc:
        await callback.answer(exc.detail[:180], show_alert=True)


@router.message(Command("check"))
async def handle_check(
    message: Message,
    command: CommandObject,
    api_client: MarketPulseBotClient,
) -> None:
    if not command.args:
        await message.answer("Usage: <code>/check MN-U2723-03</code>")
        return
    try:
        res = await api_client.trigger_sku_scrape(
            sku=command.args.strip(),
            chat_id=message.chat.id,
        )
        await message.answer(
            f"Queued <b>{res['queued_runs']}</b> scrape(s) for "
            f"<code>{html.escape(str(res['sku']))}</code>."
        )
    except BotApiError as exc:
        await message.answer(f"Error: {html.escape(exc.detail)}")