"""
Единый AI-клиент для BeeTeacher.

Основной режим — локальная модель через Ollama. Если Ollama недоступен,
функции возвращают None, а бот использует локальные учебные правила.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from config import AI_PROVIDER, AI_TIMEOUT_SECONDS, OLLAMA_BASE_URL, OLLAMA_MODEL


class AIClient:
    def __init__(
        self,
        provider: str = AI_PROVIDER,
        model: str = OLLAMA_MODEL,
        base_url: str = OLLAMA_BASE_URL,
        timeout: int = AI_TIMEOUT_SECONDS,
    ):
        self.provider = provider
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def is_enabled(self) -> bool:
        return self.provider == "ollama" and bool(self.model)

    def is_available(self) -> bool:
        if not self.is_enabled():
            return False
        try:
            request = urllib.request.Request(f"{self.base_url}/api/tags")
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status == 200
        except (OSError, urllib.error.URLError):
            return False

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.4) -> str | None:
        if not self.is_enabled():
            return None

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        data = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            print(f"AI недоступен: {exc}")
            return None

        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return None

        message = body.get("message") or {}
        content = message.get("content")
        return content.strip() if isinstance(content, str) and content.strip() else None

    def prompt(self, system: str, user: str, temperature: float = 0.4) -> str | None:
        return self.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
        )


ai_client = AIClient()


def ask_ai(system: str, user: str, temperature: float = 0.4) -> str | None:
    return ai_client.prompt(system, user, temperature=temperature)
