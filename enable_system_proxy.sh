#!/usr/bin/env bash
set -euo pipefail

HOST="${1:-127.0.0.1}"
PORT="${2:-9050}"

if ! command -v gsettings >/dev/null 2>&1; then
  echo "gsettings не найден. Включите SOCKS proxy вручную в настройках сети."
  echo "Host: ${HOST}"
  echo "Port: ${PORT}"
  exit 1
fi

gsettings set org.gnome.system.proxy mode 'manual'
gsettings set org.gnome.system.proxy.socks host "${HOST}"
gsettings set org.gnome.system.proxy.socks port "${PORT}"

echo "Системный SOCKS proxy включён: socks5://${HOST}:${PORT}"
echo "Для Telegram Desktop также можно указать этот proxy внутри приложения:"
echo "Settings -> Advanced -> Connection type -> Use custom proxy -> SOCKS5"
echo "Host: ${HOST}, Port: ${PORT}"
