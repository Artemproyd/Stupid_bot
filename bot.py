import asyncio
import logging
from typing import Optional
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo

from config import BOT_TOKEN, TELEGRAM_PROXY_URL, WEBAPP_URL, get_openai_api_key, is_openai_configured
from ai_client import ai_client
from models import init_db
from handlers_new import setup_routers  # Используем новые красивые кнопки
from lesson_handlers import setup_lesson_generation_handlers
from lesson_generator import initialize_lesson_generator


def _build_proxy_candidates(configured_proxy: Optional[str]) -> list[Optional[str]]:
    candidates: list[Optional[str]] = []
    if configured_proxy:
        candidates.append(configured_proxy)
    candidates.append("socks5://127.0.0.1:9050")
    candidates.append(None)

    unique: list[Optional[str]] = []
    for item in candidates:
        if item not in unique:
            unique.append(item)
    return unique


async def _probe_telegram(token: str, proxy_url: Optional[str]) -> tuple[bool, Optional[str]]:
    session = None
    bot = None
    try:
        if proxy_url:
            session = AiohttpSession(proxy=proxy_url)
        bot = Bot(
            token=token,
            session=session,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        await asyncio.wait_for(bot.get_me(), timeout=20)
        return True, None
    except RuntimeError:
        return (
            False,
            "Для SOCKS/HTTP proxy нужен пакет aiohttp-socks "
            "(ставится автоматически через start_beeteacher.py).",
        )
    except Exception as exc:
        return False, str(exc)
    finally:
        if bot is not None:
            await bot.session.close()


async def _select_working_proxy(token: str, configured_proxy: Optional[str]) -> Optional[str]:
    last_error: Optional[str] = None
    for proxy_url in _build_proxy_candidates(configured_proxy):
        label = proxy_url or "без прокси"
        print(f"🔎 Проверяю доступ к Telegram: {label}")
        ok, error = await _probe_telegram(token, proxy_url)
        if ok:
            if proxy_url:
                print(f"🌐 Telegram Bot API будет работать через прокси: {proxy_url}")
            else:
                print("✅ Telegram Bot API доступен напрямую (без прокси)")
            return proxy_url
        last_error = error

    raise RuntimeError(
        "Не удалось подключиться к Telegram ни через заданный прокси, ни через Tor (127.0.0.1:9050), ни напрямую. "
        f"Последняя ошибка: {last_error or 'неизвестно'}"
    )


async def main():
    logging.basicConfig(level=logging.INFO)
    if not BOT_TOKEN:
        raise RuntimeError(
            "BOT_TOKEN не задан. Укажите его в переменной окружения BOT_TOKEN, "
            "в файле .env или в локальном файле bot_token.txt."
        )
    
    # Инициализация базы данных
    init_db()
    
    # Инициализация генератора уроков
    api_key = get_openai_api_key() if is_openai_configured() else None
    initialize_lesson_generator(api_key)
    
    if api_key:
        print("✅ Генератор уроков инициализирован с ChatGPT API")
    elif ai_client.is_available():
        print(f"✅ Локальная нейронка Ollama доступна: {ai_client.model}")
    else:
        print("⚠️ Нейронка не подключена: OpenAI не настроен, Ollama не отвечает.")
        print("💡 Базовые уроки и локальные правила доступны!")
    
    selected_proxy = await _select_working_proxy(BOT_TOKEN, TELEGRAM_PROXY_URL)
    session = AiohttpSession(proxy=selected_proxy) if selected_proxy else None

    bot = Bot(
        token=BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )

    await bot.delete_webhook(drop_pending_updates=False)

    # Кнопка «Меню» (Mini App) внизу чата хранится на стороне Telegram; без обновления
    # там остаётся старый URL (например от pinggy/ngrok), даже если .env уже исправлен.
    if WEBAPP_URL:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Mini App",
                web_app=WebAppInfo(url=WEBAPP_URL),
            )
        )
        print(f"✅ Кнопка меню Mini App обновлена: {WEBAPP_URL}")
    else:
        await bot.set_chat_menu_button(menu_button=MenuButtonDefault())
        print("ℹ️ WEBAPP_URL не задан — для чата сброшено меню на стандартное (без Mini App URL).")

    dp = Dispatcher()
    
    # Регистрируем обработчики
    router = setup_routers()
    dp.include_router(router)

    # Регистрируем обработчики генерации уроков
    setup_lesson_generation_handlers(router)
    
    print("🚀 Бот запущен!")
    print("📚 Доступные команды:")
    print("   /start - Начало работы")
    print("   /lessons - Список уроков")
    print("   /test - Тестирование уровня")
    print("   /dictionary - Работа со словарем")
    print("   /generate_lesson - Создать персональный урок")
    print("   /lesson_stats - Статистика обучения")
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())