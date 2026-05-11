"""
Проверка доступа к Telegram Bot API напрямую или через TELEGRAM_PROXY_URL.
Не запускает polling и не меняет данные.
"""

from __future__ import annotations

import asyncio

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode

from config import BOT_TOKEN, TELEGRAM_PROXY_URL


async def main() -> int:
    if not BOT_TOKEN:
        print("BOT_TOKEN не задан в .env или bot_token.txt")
        return 1

    try:
        session = AiohttpSession(proxy=TELEGRAM_PROXY_URL) if TELEGRAM_PROXY_URL else None
    except RuntimeError as exc:
        print("Для проверки через SOCKS/HTTP proxy нужен пакет aiohttp-socks.")
        print("Установите его командой:")
        print("  python3 -m pip install --target .deps aiohttp-socks")
        raise SystemExit(3) from exc
    if TELEGRAM_PROXY_URL:
        print(f"Проверяю Telegram через прокси: {TELEGRAM_PROXY_URL}")
    else:
        print("Проверяю Telegram без прокси")

    bot = Bot(
        token=BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )

    try:
        me = await asyncio.wait_for(bot.get_me(), timeout=20)
    except Exception as exc:
        print(f"Telegram API недоступен: {exc}")
        return 2
    finally:
        await bot.session.close()

    print(f"Telegram API доступен. Бот: @{me.username} ({me.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
