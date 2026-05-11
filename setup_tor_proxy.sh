#!/usr/bin/env bash
set -euo pipefail

echo "Устанавливаю Tor как локальный SOCKS5 proxy."
echo "Будет нужен пароль sudo."

sudo apt update
sudo apt install -y tor
sudo systemctl enable --now tor

echo
echo "Tor SOCKS5 proxy должен быть доступен здесь:"
echo "  socks5://127.0.0.1:9050"
echo
echo "Проверка:"
echo "  TELEGRAM_PROXY_URL=socks5://127.0.0.1:9050 PYTHONPATH=.deps:. python3 check_telegram_proxy.py"
