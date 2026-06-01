"""
Единый AI-клиент для BeeTeacher.

Основной режим — локальная модель через Ollama. Если Ollama недоступен,
клиент пробует OpenAI при наличии ключа, иначе функции возвращают None,
а бот использует локальные учебные правила.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

from config import (
    AI_PROVIDER,
    AI_TIMEOUT_SECONDS,
    OLLAMA_BASE_URL,
    OLLAMA_MODEL,
    OPENAI_MODEL,
    get_openai_api_key,
)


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
        self.openai_model = OPENAI_MODEL
        self._last_error_log_at = 0.0

    def is_enabled(self) -> bool:
        if self.provider == "ollama":
            return bool(self.model)
        if self.provider == "openai":
            return bool(self._openai_api_key())
        if self.provider == "auto":
            return bool(self.model) or bool(self._openai_api_key())
        return False

    def is_available(self) -> bool:
        if self.provider in {"ollama", "openai", "auto"} and self._openai_api_key():
            return True
        if self.provider not in {"ollama", "auto"} or not self.model:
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

        if self.provider in {"ollama", "auto"} and self.model:
            content = self._ollama_chat(messages, temperature)
            if content:
                return content

        if self.provider in {"openai", "auto", "ollama"}:
            return self._openai_chat(messages, temperature)

        return None

    def _ollama_chat(self, messages: list[dict[str, str]], temperature: float) -> str | None:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": 1024,
                "num_predict": 512,
            },
        }
        raw, error = self._post_json(f"{self.base_url}/api/chat", payload, self.timeout)
        if raw:
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = {}
            message = body.get("message") or {}
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()

        generated = self._ollama_generate(messages, temperature)
        if generated:
            return generated

        self._log_ai_error(error or "Ollama вернул пустой ответ")
        return None

    def _ollama_generate(self, messages: list[dict[str, str]], temperature: float) -> str | None:
        prompt = self._messages_to_prompt(messages)
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": 1024,
                "num_predict": 512,
            },
        }
        raw, _ = self._post_json(f"{self.base_url}/api/generate", payload, self.timeout)
        if not raw:
            return None
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return None
        content = body.get("response")
        return content.strip() if isinstance(content, str) and content.strip() else None

    def _openai_chat(self, messages: list[dict[str, str]], temperature: float) -> str | None:
        api_key = self._openai_api_key()
        if not api_key:
            return None

        payload: dict[str, Any] = {
            "model": self.openai_model,
            "messages": messages,
            "temperature": temperature,
        }
        raw, error = self._post_json(
            "https://api.openai.com/v1/chat/completions",
            payload,
            self.timeout,
            headers={"Authorization": f"Bearer {api_key}"},
        )
        if not raw:
            self._log_ai_error(error or "OpenAI вернул пустой ответ")
            return None

        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            return None
        choices = body.get("choices") or []
        if not choices:
            return None
        message = choices[0].get("message") or {}
        content = message.get("content")
        return content.strip() if isinstance(content, str) and content.strip() else None

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        timeout: int,
        headers: dict[str, str] | None = None,
    ) -> tuple[str | None, str | None]:
        data = json.dumps(payload).encode("utf-8")
        request_headers = {"Content-Type": "application/json"}
        if headers:
            request_headers.update(headers)
        raw = None
        last_error = None
        for attempt in range(2):
            request = urllib.request.Request(
                url,
                data=data,
                headers=request_headers,
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read().decode("utf-8")
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
                last_error = f"HTTP Error {exc.code}: {exc.reason}. {detail}".strip()
            except (OSError, urllib.error.URLError, TimeoutError) as exc:
                last_error = str(exc)
            if attempt == 0:
                time.sleep(0.6)
                continue
        return raw, last_error

    def _messages_to_prompt(self, messages: list[dict[str, str]]) -> str:
        parts = []
        for message in messages:
            role = str(message.get("role") or "user").strip()
            content = str(message.get("content") or "").strip()
            if content:
                parts.append(f"{role}:\n{content}")
        return "\n\n".join(parts) + "\n\nassistant:\n"

    def _openai_api_key(self) -> str | None:
        try:
            return get_openai_api_key()
        except Exception:
            return None

    def _log_ai_error(self, error: object) -> None:
        now = time.monotonic()
        if now - self._last_error_log_at < 60:
            return
        self._last_error_log_at = now
        print(f"AI недоступен: {error}")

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
