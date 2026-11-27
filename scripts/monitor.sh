#!/usr/bin/env bash
# Мониторинг: состояние контейнеров, ресурсы, здоровье, метрики и анализ логов
source "$(dirname "$0")/common.sh"
echo "=== Состояние контейнеров ==="
docker compose ps
echo; echo "=== Использование ресурсов ==="
docker stats --no-stream --format "table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.NetIO}}"
echo; echo "=== Проверка здоровья ==="
curl -s -w "  (HTTP %{http_code})\n" "$APP_URL/health" || echo "сервис недоступен"
echo; echo "=== Метрики приложения ==="
curl -s "$APP_URL/metrics" || true
echo; echo "=== Анализ логов приложения (последние 500 строк) ==="
LOGS=$(docker compose logs --no-color --tail 500 app 2>&1)
echo "Запросов в логе:      $(echo "$LOGS" | grep -c ' -> ' || true)"
echo "Предупреждений (WARNING): $(echo "$LOGS" | grep -c 'WARNING' || true)"
echo "Ошибок (ERROR):       $(echo "$LOGS" | grep -c 'ERROR' || true)"
echo "Последние предупреждения и ошибки:"
echo "$LOGS" | grep -E 'WARNING|ERROR' | tail -5 || echo "  нет"
