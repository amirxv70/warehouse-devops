#!/usr/bin/env bash
# Общие настройки для всех скриптов: переход в корень проекта и загрузка .env
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1                  # Git Bash на Windows: не переделывать пути вида /var/...
if [ ! -f .env ]; then
  cp .env.example .env
  echo "[INFO] Создан .env из .env.example"
fi
set -a; . ./.env; set +a
APP_URL="http://localhost:${APP_PORT:-8000}"

wait_healthy() {
  for i in $(seq 1 30); do
    if curl -fs "$APP_URL/health" >/dev/null 2>&1; then echo "[OK] Сервис доступен: $APP_URL"; return 0; fi
    sleep 2
  done
  echo "[FAIL] Сервис не ответил за 60 секунд"; return 1
}
