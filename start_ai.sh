#!/usr/bin/env bash
set -euo pipefail

MODEL="${1:-${OLLAMA_MODEL:-qwen2.5:1.5b}}"

if ! command -v ollama >/dev/null 2>&1; then
  echo "Ollama не установлен."
  echo "Запусти сначала: ./setup_ollama.sh ${MODEL}"
  exit 1
fi

if ! ollama list >/dev/null 2>&1; then
  echo "Запускаю Ollama server..."
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in {1..15}; do
    if ollama list >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
fi

if ! ollama list >/dev/null 2>&1; then
  echo "Ollama server не отвечает. Последний лог:"
  tail -n 20 /tmp/ollama.log 2>/dev/null || true
  exit 1
fi

echo "Проверяю модель ${MODEL}..."
if ! ollama list | awk '{print $1}' | grep -Fxq "${MODEL}"; then
  echo "Модель не найдена, скачиваю: ${MODEL}"
  ollama pull "${MODEL}"
fi

echo "Ollama готов: http://127.0.0.1:11434, модель ${MODEL}"
