#!/usr/bin/env bash
set -euo pipefail

if ! command -v gsettings >/dev/null 2>&1; then
  echo "gsettings не найден. Отключите proxy вручную в настройках сети."
  exit 1
fi

gsettings set org.gnome.system.proxy mode 'none'

echo "Системный proxy выключен."
