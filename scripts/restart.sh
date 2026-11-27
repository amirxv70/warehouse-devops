#!/usr/bin/env bash
# Перезапуск приложения без остановки базы данных и проверка готовности
source "$(dirname "$0")/common.sh"
docker compose restart app
wait_healthy
docker compose ps
