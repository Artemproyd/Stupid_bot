#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 0 ]]; then
  export TELEGRAM_PROXY_URL="$1"
fi

echo "Запускаю BeeTeacher."
echo "Прокси можно передать так:"
echo "  ./start_with_proxy.sh socks5://127.0.0.1:1080"
echo "Если прокси не задан, бот сам попробует:"
echo "  1) TELEGRAM_PROXY_URL из окружения/.env"
echo "  2) локальный Tor socks5://127.0.0.1:9050"
echo "  3) прямое подключение"
PYTHONUNBUFFERED=1 PYTHONPATH=".deps:." python3 -u start_beeteacher.py
