#!/usr/bin/env bash
# BeeTeacher — быстрая настройка VPS (Web App + опционально бот)
#
# Перед запуском на сервере:
#   1) Склонируй репозиторий, положи .env в каталог проекта (рядом с bot.py).
#   2) В .env укажи минимум: BOT_TOKEN, FLASK_SECRET_KEY, WEBAPP_URL=https://ТВОЙ-ДОМЕН
#      (после nginx+SSL домен должен совпадать с WEBAPP_URL для Mini App).
#
# Запуск (от root на Ubuntu 22.04/24.04):
#   chmod +x vps_quick_setup.sh
#   export DOMAIN=example.com                    # домен, A-запись → IP сервера; для шага nginx+HTTPS
#   export PROJECT_ROOT=/opt/beeteacher/Stupid_bot/111
#   # если клонировал весь монорепо, как локально: Stupid_bot/Stupid_bot/111:
#   # export PROJECT_ROOT=/opt/beeteacher/Stupid_bot/Stupid_bot/111
#   export INSTALL_BOT=1                       # 1 = systemd для bot.py; 0 = только веб
#   ./vps_quick_setup.sh
#
# Если DOMAIN не задан — ставятся только пакеты, venv и сервис веба на 127.0.0.1:5000
# (для Telegram Mini App всё равно нужен HTTPS на домене — задай DOMAIN и перезапусти скрипт
#  или настрой nginx вручную).

set -euo pipefail

PROJECT_ROOT="${PROJECT_ROOT:-/opt/beeteacher/Stupid_bot/111}"
DOMAIN="${DOMAIN:-}"
INSTALL_BOT="${INSTALL_BOT:-1}"
WEB_PORT="${WEB_PORT:-5000}"
SERVICE_USER="${SERVICE_USER:-root}"

die() { echo "Ошибка: $*" >&2; exit 1; }

if [[ "${EUID}" -ne 0 ]]; then
  die "Запусти скрипт от root: sudo $0"
fi

if [[ ! -d "$PROJECT_ROOT" ]]; then
  die "Нет каталога $PROJECT_ROOT — проверь путь или задай PROJECT_ROOT=..."
fi

if [[ ! -f "$PROJECT_ROOT/bot.py" ]]; then
  die "В $PROJECT_ROOT не найден bot.py — задай правильный PROJECT_ROOT"
fi

if [[ ! -f "$PROJECT_ROOT/.env" ]]; then
  die "Нет $PROJECT_ROOT/.env — залей .env на сервер"
fi

chmod 600 "$PROJECT_ROOT/.env" || true

echo "==> Пакеты apt"
apt-get update -qq
apt-get install -y \
  python3 python3-venv python3-pip \
  nginx \
  certbot python3-certbot-nginx

echo "==> Python venv и зависимости"
cd "$PROJECT_ROOT"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck source=/dev/null
source .venv/bin/activate
pip install -U pip wheel
pip install -r requirements.txt
pip install gunicorn

GUNICORN="$PROJECT_ROOT/.venv/bin/gunicorn"
PYTHON="$PROJECT_ROOT/.venv/bin/python"
[[ -x "$GUNICORN" ]] || die "gunicorn не установлен"

echo "==> systemd: beeteacher-web (Mini App)"
cat >/etc/systemd/system/beeteacher-web.service <<EOF
[Unit]
Description=BeeTeacher Mini App (Flask + gunicorn)
After=network.target

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_USER}
WorkingDirectory=${PROJECT_ROOT}
EnvironmentFile=${PROJECT_ROOT}/.env
ExecStart=${GUNICORN} -w 2 -b 127.0.0.1:${WEB_PORT} --timeout 120 webapp.app_simple:app
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable beeteacher-web
systemctl restart beeteacher-web

if [[ "${INSTALL_BOT}" == "1" ]]; then
  echo "==> systemd: beeteacher-bot"
  cat >/etc/systemd/system/beeteacher-bot.service <<EOF
[Unit]
Description=BeeTeacher Telegram bot
After=network.target beeteacher-web.service

[Service]
Type=simple
User=${SERVICE_USER}
Group=${SERVICE_USER}
WorkingDirectory=${PROJECT_ROOT}
EnvironmentFile=${PROJECT_ROOT}/.env
ExecStart=${PYTHON} -u bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
  systemctl enable beeteacher-bot
  systemctl restart beeteacher-bot
else
  systemctl disable beeteacher-bot 2>/dev/null || true
  systemctl stop beeteacher-bot 2>/dev/null || true
fi

if [[ -n "$DOMAIN" ]]; then
  echo "==> nginx + TLS для $DOMAIN"
  cat >/etc/nginx/sites-available/beeteacher <<NGX
server {
    listen 80;
    server_name ${DOMAIN};

    location / {
        proxy_pass http://127.0.0.1:${WEB_PORT};
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
NGX
  ln -sf /etc/nginx/sites-available/beeteacher /etc/nginx/sites-enabled/beeteacher
  nginx -t
  systemctl reload nginx

  echo "==> certbot (введи email и согласись с условиями, если спросит)"
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email || \
    certbot --nginx -d "$DOMAIN"

  echo "==> UFW (если включён)"
  if command -v ufw >/dev/null 2>&1; then
    ufw allow OpenSSH || true
    ufw allow 'Nginx Full' || true
    ufw --force enable || true
  fi
else
  echo ""
  echo ">>> DOMAIN не задан — nginx и HTTPS не настраивались."
  echo "    Mini App в Telegram требует https:// на твоём домене."
  echo "    Повтори: export DOMAIN=твой-домен.ru && $0"
  echo ""
fi

echo ""
echo "Готово."
echo "  Web (локально на сервере): curl -sI http://127.0.0.1:${WEB_PORT}/health"
echo "  Логи веба: journalctl -u beeteacher-web -f"
if [[ "${INSTALL_BOT}" == "1" ]]; then
  echo "  Логи бота: journalctl -u beeteacher-bot -f"
fi
echo "  Статус: systemctl status beeteacher-web beeteacher-bot --no-pager"
