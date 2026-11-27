#!/usr/bin/env bash
# Остановка инфраструктуры (данные в томе pgdata сохраняются)
source "$(dirname "$0")/common.sh"
docker compose down
echo "[OK] Контейнеры остановлены, том pgdata сохранён"
