#!/usr/bin/env bash
# Если процесс убивают (OOM, SIGKILL, случайное закрытие терминала) — поднимает снова.
# Запуск из папки 111:  ./run_forever.sh
# Со своим прокси:     ./run_forever.sh socks5://127.0.0.1:1080
set -uo pipefail
cd "$(dirname "$0")"
echo "BeeTeacher: вечный перезапуск. Остановка: Ctrl+C"
while true; do
  echo ""
  echo "=== $(date -Iseconds) запуск ==="
  ./start_with_proxy.sh "$@" || true
  echo "=== $(date -Iseconds) упал/остановлен, пауза 8 с ==="
  sleep 8
done
