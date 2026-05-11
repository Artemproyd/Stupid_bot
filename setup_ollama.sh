#!/usr/bin/env bash
set -euo pipefail

MODEL="${1:-qwen2.5:3b}"

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama не найден. Устанавливаю через официальный скрипт."
  echo "Система попросит пароль sudo."
  curl -fsSL https://ollama.com/install.sh | sh
fi

echo "Запускаю/проверяю сервис Ollama..."
if ! pgrep -x ollama >/dev/null 2>&1; then
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  sleep 3
fi

echo "Скачиваю модель: ${MODEL}"
ollama pull "${MODEL}"

echo
echo "Готово. Проверка:"
ollama run "${MODEL}" "Ответь одним словом: ready"
