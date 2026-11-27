#!/usr/bin/env bash
# Моделирование отказа: остановка базы данных и проверка поведения приложения
source "$(dirname "$0")/common.sh"
echo "=== 1. Исходное состояние ==="
curl -s -w "  (HTTP %{http_code})\n" "$APP_URL/health"
echo; echo "=== 2. Отказ: останавливаем контейнер базы данных ==="
docker compose stop db
sleep 2
curl -s -w "  (HTTP %{http_code})\n" "$APP_URL/health"
curl -s -w "  (HTTP %{http_code})\n" "$APP_URL/api/products"
echo; echo "=== 3. Логи приложения во время отказа ==="
docker compose logs --no-color --tail 6 app | grep -E 'ERROR|WARNING|->' || true
echo; echo "=== 4. Восстановление: запускаем базу ==="
docker compose start db
wait_healthy
curl -s -w "  (HTTP %{http_code})\n" "$APP_URL/health"
docker compose ps
