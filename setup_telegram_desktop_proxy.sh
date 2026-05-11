#!/usr/bin/env bash
set -euo pipefail

echo "Настройка локального SOCKS5 прокси для Telegram Desktop (через Tor)"
echo

if ! command -v tor >/dev/null 2>&1; then
  echo "Tor не найден. Устанавливаю (понадобится sudo пароль)..."
  sudo apt update
  sudo apt install -y tor
fi

echo "Запускаю Tor service..."
sudo systemctl enable --now tor

echo
echo "Прокси готов: socks5://127.0.0.1:9050"
echo
echo "Открой Telegram Desktop и выстави:"
echo "Settings -> Advanced -> Connection type -> Use custom proxy -> SOCKS5"
echo "Host: 127.0.0.1"
echo "Port: 9050"
echo
echo "Если Telegram уже открыт — после смены прокси перезапусти приложение."
