"""
Резервный переводчик для коротких английских слов и фраз.

Использует публичный Google Translate endpoint без дополнительных зависимостей.
Если сеть недоступна или ответ не распознан, возвращает пустую строку.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request


_CACHE: dict[str, str] = {}
_LAST_ERROR_LOG_AT = 0.0


def translate_english_to_russian(text: str, timeout: int = 8) -> str:
    cleaned = " ".join(str(text or "").strip().split())
    if not cleaned:
        return ""

    cache_key = cleaned.lower()
    cached = _CACHE.get(cache_key)
    if cached is not None:
        return cached

    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": "en",
            "tl": "ru",
            "dt": "t",
            "q": cleaned,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    request = urllib.request.Request(url, headers={"User-Agent": "BeeTeacher/1.0"})

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
        data = json.loads(raw)
    except (OSError, TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
        _log_translation_error(exc)
        _CACHE[cache_key] = ""
        return ""

    parts = []
    if isinstance(data, list) and data and isinstance(data[0], list):
        for item in data[0]:
            if isinstance(item, list) and item and isinstance(item[0], str):
                parts.append(item[0])

    translated = " ".join(parts).strip()
    if translated.lower() == cleaned.lower():
        translated = ""
    _CACHE[cache_key] = translated[:200]
    return _CACHE[cache_key]


def translate_words_english_to_russian(words: list[str], timeout: int = 8) -> dict[str, str]:
    result: dict[str, str] = {}
    for word in words:
        cleaned = " ".join(str(word or "").strip().lower().split())
        if not cleaned:
            continue
        translated = translate_english_to_russian(cleaned, timeout=timeout)
        if translated:
            result[cleaned] = translated
    return result


def _log_translation_error(error: object) -> None:
    global _LAST_ERROR_LOG_AT
    now = time.monotonic()
    if now - _LAST_ERROR_LOG_AT < 60:
        return
    _LAST_ERROR_LOG_AT = now
    print(f"Переводчик недоступен: {error}")
