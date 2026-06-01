#!/usr/bin/env bash
# ============================================================================
# BeeTeacher — ОДИН файл для развёртывания на чистом сервере.
#
# Что делает:
#   1) ставит системные пакеты (git, python, nginx, certbot);
#   2) клонирует (или обновляет) проект с GitHub;
#   3) создаёт .env с твоими токенами (если его ещё нет);
#   4) создаёт venv и ставит зависимости;
#   5) поднимает systemd-сервисы: beeteacher-web (Mini App) и beeteacher-bot;
#   6) при заданном DOMAIN настраивает nginx + HTTPS (Let's Encrypt).
#
# КАК ЗАПУСТИТЬ НА СЕРВЕРЕ (от root):
#   chmod +x deploy_server.sh
#   ./deploy_server.sh
#
# Можно переопределить параметры через переменные окружения, например:
#   DOMAIN=beeteacher.ddns.net BOT_TOKEN=123:abc ./deploy_server.sh
#   INSTALL_BOT=0 ./deploy_server.sh        # только веб, без бота
# ============================================================================

set -euo pipefail

# ----------------------------- НАСТРОЙКИ ------------------------------------
GIT_URL="${GIT_URL:-https://github.com/Artemproyd/Stupid_bot.git}"
INSTALL_DIR="${INSTALL_DIR:-/opt/beeteacher}"
# В репозитории код лежит в подкаталоге 111/ — это и есть корень проекта.
PROJECT_ROOT="${PROJECT_ROOT:-$INSTALL_DIR/Stupid_bot/111}"

DOMAIN="${DOMAIN:-}"                 # напр. beeteacher.ddns.net — для nginx+HTTPS
INSTALL_BOT="${INSTALL_BOT:-1}"      # 1 = поднимать Telegram-бота, 0 = только веб
WEB_PORT="${WEB_PORT:-5000}"
SERVICE_USER="${SERVICE_USER:-root}"

# Значения для .env (подставляются, только если .env ещё не создан).
BOT_TOKEN="${BOT_TOKEN:-5784016543:AAHfUWU5Dr4vSE2vu5d41uj0ecmi77DUpiE}"
WEBAPP_URL="${WEBAPP_URL:-https://beeteacher.ddns.net}"
OPENAI_API_KEY="${OPENAI_API_KEY:-}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-change-me}"
FLASK_SECRET_KEY="${FLASK_SECRET_KEY:-change-me}"
DB_PATH="${DB_PATH:-bot_database.db}"
# На зарубежном VPS прокси обычно не нужен. Если Telegram заблокирован —
# впиши сюда socks5://IP:PORT, иначе оставь пустым.
TELEGRAM_PROXY_URL="${TELEGRAM_PROXY_URL:-}"
# ----------------------------------------------------------------------------

log() { echo -e "\n==> $*"; }
die() { echo "Ошибка: $*" >&2; exit 1; }

if [[ "${EUID}" -ne 0 ]]; then
  die "Запусти от root:  sudo bash $0"
fi

log "Системные пакеты (apt)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y \
  git curl ca-certificates \
  python3 python3-venv python3-pip \
  nginx \
  certbot python3-certbot-nginx

log "Клонирование/обновление репозитория"
mkdir -p "$INSTALL_DIR"
REPO_DIR="$INSTALL_DIR/Stupid_bot"
if [[ -d "$REPO_DIR/.git" ]]; then
  echo "Репозиторий уже есть — делаю git pull"
  git -C "$REPO_DIR" pull --ff-only || echo "git pull не удался, продолжаю с тем, что есть"
else
  git clone "$GIT_URL" "$REPO_DIR"
fi

[[ -f "$PROJECT_ROOT/bot.py" ]] || die "Не найден $PROJECT_ROOT/bot.py — проверь PROJECT_ROOT"

log "Создание .env (если ещё нет)"
ENV_FILE="$PROJECT_ROOT/.env"
if [[ -f "$ENV_FILE" ]]; then
  echo ".env уже существует — оставляю как есть"
else
  cat >"$ENV_FILE" <<EOF
BOT_TOKEN=${BOT_TOKEN}
OPENAI_API_KEY=${OPENAI_API_KEY}
ADMIN_PASSWORD=${ADMIN_PASSWORD}
FLASK_SECRET_KEY=${FLASK_SECRET_KEY}
DB_PATH=${DB_PATH}
TELEGRAM_PROXY_URL=${TELEGRAM_PROXY_URL}
WEBAPP_URL=${WEBAPP_URL}
EOF
  echo ".env создан: $ENV_FILE"
fi
chmod 600 "$ENV_FILE" || true

log "Python venv и зависимости"
cd "$PROJECT_ROOT"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv
fi
# shellcheck source=/dev/null
source .venv/bin/activate
pip install -U pip wheel
if [[ -f requirements-linux.txt ]]; then
  pip install -r requirements-linux.txt
else
  pip install -r requirements.txt
fi
pip install gunicorn

GUNICORN="$PROJECT_ROOT/.venv/bin/gunicorn"
PYTHON="$PROJECT_ROOT/.venv/bin/python"
[[ -x "$GUNICORN" ]] || die "gunicorn не установился"

log "systemd: beeteacher-web (Mini App)"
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
  log "systemd: beeteacher-bot"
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
  log "nginx + TLS для $DOMAIN"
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
  rm -f /etc/nginx/sites-enabled/default
  nginx -t && systemctl reload nginx

  log "certbot (получение HTTPS-сертификата)"
  certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email || \
    echo "certbot не смог автоматически — настрой вручную: certbot --nginx -d $DOMAIN"

  if command -v ufw >/dev/null 2>&1; then
    ufw allow OpenSSH || true
    ufw allow 'Nginx Full' || true
    ufw --force enable || true
  fi
else
  echo ""
  echo ">>> DOMAIN не задан — nginx/HTTPS не настраивались."
  echo "    Для Telegram Mini App нужен https:// на домене."
  echo "    Повтори с доменом:  DOMAIN=твой-домен ./deploy_server.sh"
fi

echo ""
echo "================ ГОТОВО ================"
echo "Проверка веба:   curl -sI http://127.0.0.1:${WEB_PORT}/health"
echo "Логи веба:       journalctl -u beeteacher-web -f"
if [[ "${INSTALL_BOT}" == "1" ]]; then
  echo "Логи бота:       journalctl -u beeteacher-bot -f"
fi
echo "Статус сервисов: systemctl status beeteacher-web beeteacher-bot --no-pager"
echo "Перезапуск:      systemctl restart beeteacher-web beeteacher-bot"
