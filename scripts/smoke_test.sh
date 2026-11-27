#!/usr/bin/env bash
# Проверка основных функций развёрнутого приложения через API
source "$(dirname "$0")/common.sh"
check() {  # check "описание" ожидаемый_код метод путь [json]
  local code
  if [ -n "${5:-}" ]; then
    code=$(curl -s -o "$RESP" -w "%{http_code}" -X "$3" -H "Content-Type: application/json" -d "$5" "$APP_URL$4")
  else
    code=$(curl -s -o "$RESP" -w "%{http_code}" -X "$3" "$APP_URL$4")
  fi
  if [ "$code" = "$2" ]; then echo "[OK]   $1 -> $code"; else echo "[FAIL] $1 -> $code (ожидался $2)"; cat "$RESP"; exit 1; fi
}
RESP=".smoke_response.json"   # временный файл в папке проекта (работает и в Git Bash)
trap 'rm -f "$RESP"' EXIT
SKU="SMOKE-$(date +%s)"
check "Сервис здоров"                 200 GET  /health
check "Добавление товара $SKU"        201 POST /api/products "{\"sku\":\"$SKU\",\"name\":\"Smoke test item\"}"
ID=$(sed -E 's/.*"id": ?([0-9]+).*/\1/' "$RESP")
check "Поступление 20 шт"             200 POST "/api/products/$ID/receipt"  '{"quantity":20,"comment":"smoke"}'
check "Списание 5 шт"                 200 POST "/api/products/$ID/writeoff" '{"quantity":5}'
check "Списание 100 шт (нет остатка)" 409 POST "/api/products/$ID/writeoff" '{"quantity":100}'
check "Некорректное количество"       400 POST "/api/products/$ID/receipt"  '{"quantity":-1}'
check "Несуществующий товар"          404 GET  /api/products/999999
check "Остаток товара"                200 GET  "/api/products/$ID"
grep -q '"quantity": \?15' "$RESP" && echo "[OK]   Остаток после операций = 15" || { echo "[FAIL] Неверный остаток"; cat "$RESP"; exit 1; }
echo "Все проверки пройдены"
