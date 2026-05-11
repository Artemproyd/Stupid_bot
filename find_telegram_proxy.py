"""
Подбор публичного прокси для Telegram Bot API.

Скачивает несколько открытых списков HTTP/SOCKS5, проверяет getMe для текущего
BOT_TOKEN и при успехе может записать TELEGRAM_PROXY_URL в .env.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import random
import re
import sys
import urllib.request

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode

from config import BASE_DIR, BOT_TOKEN


SOURCES = [
    ("socks5", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks5/data.txt"),
    ("socks5", "https://cdn.jsdelivr.net/gh/databay-labs/free-proxy-list/socks5.txt"),
    ("socks5", "https://raw.githubusercontent.com/prxchk/proxy-list/main/socks5.txt"),
    ("socks5", "https://vakhov.github.io/fresh-proxy-list/socks5.txt"),
    ("http", "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/http/data.txt"),
    ("http", "https://raw.githubusercontent.com/prxchk/proxy-list/main/http.txt"),
    ("http", "https://vakhov.github.io/fresh-proxy-list/http.txt"),
]


def normalize_proxy(line: str, default_scheme: str) -> str | None:
    value = line.strip()
    if not value or value.startswith("#"):
        return None

    match = re.search(r"(?:(socks5|socks4|http|https)://)?([A-Za-z0-9_.:-]+):(\d{2,5})", value)
    if not match:
        return None

    scheme = match.group(1) or default_scheme
    host = match.group(2)
    port = match.group(3)
    if host.startswith(":"):
        return None
    return f"{scheme}://{host}:{port}"


def fetch_source(scheme: str, url: str, timeout: int = 20) -> list[str]:
    print(f"Скачиваю список: {url}")
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "BeeTeacher proxy checker"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            text = response.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"  не удалось скачать: {exc}")
        return []

    proxies = []
    for line in text.splitlines():
        proxy = normalize_proxy(line, scheme)
        if proxy:
            proxies.append(proxy)
    print(f"  найдено кандидатов: {len(proxies)}")
    return proxies


async def test_proxy(proxy_url: str, timeout: int) -> str | None:
    try:
        session = AiohttpSession(proxy=proxy_url)
        bot = Bot(
            token=BOT_TOKEN,
            session=session,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        try:
            me = await asyncio.wait_for(bot.get_me(), timeout=timeout)
        finally:
            await bot.session.close()
    except Exception:
        return None

    print(f"РАБОТАЕТ: {proxy_url} -> @{me.username}")
    return proxy_url


async def confirm_proxy(proxy_url: str, timeout: int, repeats: int) -> str | None:
    for attempt in range(repeats):
        result = await test_proxy(proxy_url, timeout)
        if not result:
            if attempt > 0:
                print(f"  отвалился при повторной проверке: {proxy_url}")
            return None
    return proxy_url


async def find_working_proxy(proxies: list[str], concurrency: int, timeout: int) -> str | None:
    queue = asyncio.Queue()
    for proxy in proxies:
        queue.put_nowait(proxy)

    found: asyncio.Future[str | None] = asyncio.get_running_loop().create_future()

    async def worker(worker_id: int) -> None:
        checked = 0
        while not queue.empty() and not found.done():
            proxy = await queue.get()
            checked += 1
            if checked % 10 == 0:
                print(f"worker {worker_id}: проверено {checked}")
            result = await confirm_proxy(proxy, timeout, repeats=2)
            if result and not found.done():
                found.set_result(result)
                return

    workers = [asyncio.create_task(worker(i + 1)) for i in range(concurrency)]
    await asyncio.wait(workers, return_when=asyncio.FIRST_COMPLETED)

    if found.done():
        for task in workers:
            task.cancel()
        return found.result()

    await asyncio.gather(*workers, return_exceptions=True)
    return found.result() if found.done() else None


def write_proxy_to_env(proxy_url: str) -> None:
    env_path = BASE_DIR / ".env"
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updated = False
    result = []
    for line in lines:
        if line.startswith("TELEGRAM_PROXY_URL="):
            result.append(f"TELEGRAM_PROXY_URL={proxy_url}")
            updated = True
        else:
            result.append(line)

    if not updated:
        result.append(f"TELEGRAM_PROXY_URL={proxy_url}")

    env_path.write_text("\n".join(result).rstrip() + "\n", encoding="utf-8")
    print("Записал TELEGRAM_PROXY_URL в .env")


def collect_proxies(limit: int) -> list[str]:
    all_proxies = []
    seen = set()
    for scheme, url in SOURCES:
        for proxy in fetch_source(scheme, url):
            if proxy not in seen:
                seen.add(proxy)
                all_proxies.append(proxy)

    random.shuffle(all_proxies)
    socks = [p for p in all_proxies if p.startswith("socks5://")]
    http = [p for p in all_proxies if p.startswith(("http://", "https://"))]
    ordered = socks + http
    return ordered[:limit]


async def async_main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=350, help="Сколько прокси проверить")
    parser.add_argument("--concurrency", type=int, default=25, help="Сколько проверок параллельно")
    parser.add_argument("--timeout", type=int, default=8, help="Таймаут одной проверки")
    parser.add_argument("--write-env", action="store_true", help="Записать рабочий прокси в .env")
    args = parser.parse_args()

    if not BOT_TOKEN:
        print("BOT_TOKEN не задан в .env или bot_token.txt")
        return 1

    proxies = collect_proxies(args.limit)
    if not proxies:
        print("Не удалось получить список прокси.")
        return 2

    print(f"Проверяю {len(proxies)} кандидатов против Telegram Bot API...")
    proxy = await find_working_proxy(proxies, args.concurrency, args.timeout)
    if not proxy:
        print("Рабочий публичный прокси не найден.")
        return 3

    if args.write_env:
        write_proxy_to_env(proxy)

    print(f"Используйте: TELEGRAM_PROXY_URL={proxy}")
    return 0


if __name__ == "__main__":
    if sys.version_info < (3, 10):
        raise SystemExit("Нужен Python 3.10+")
    raise SystemExit(asyncio.run(async_main()))
