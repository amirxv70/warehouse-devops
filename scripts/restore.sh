#!/usr/bin/env bash
# Восстановление копии в тестовую базу warehouse_restore и проверка данных.
#   bash scripts/restore.sh                - последняя копия -> тестовая база
#   bash scripts/restore.sh файл.sql        - выбранная копия -> тестовая база
#   bash scripts/restore.sh файл.sql --main - восстановить рабочую базу (после аварии)
source "$(dirname "$0")/common.sh"
FILE="${1:-$(ls -1t backups/warehouse_*.sql 2>/dev/null | head -1)}"
[ -n "$FILE" ] && [ -f "$FILE" ] || { echo "[FAIL] Нет файла копии"; exit 1; }
sha256sum -c "$FILE.sha256" >/dev/null 2>&1 && echo "[OK] Контрольная сумма копии совпадает" \
  || { echo "[FAIL] Копия повреждена: контрольная сумма не совпадает"; exit 1; }
PSQL="docker compose exec -T db psql -U $POSTGRES_USER -v ON_ERROR_STOP=1 -q"
START=$(date +%s)
if [ "${2:-}" = "--main" ]; then
  TARGET="$POSTGRES_DB"
  docker compose stop app >/dev/null
  $PSQL -d postgres -c "DROP DATABASE IF EXISTS $TARGET WITH (FORCE);" -c "CREATE DATABASE $TARGET;"
else
  TARGET="warehouse_restore"
  $PSQL -d postgres -c "DROP DATABASE IF EXISTS $TARGET;" -c "CREATE DATABASE $TARGET;" 2>/dev/null
fi
$PSQL -d "$TARGET" < "$FILE" > /dev/null   # служебный вывод psql не нужен
echo "[OK] Копия $FILE восстановлена в базу $TARGET за $(( $(date +%s) - START )) с"
count() { docker compose exec -T db psql -U "$POSTGRES_USER" -d "$1" -tAc "$2"; }
for t in products movements; do
  in_dump=$(awk -v t="$t" '$0 ~ "^COPY public."t" " {f=1; next} /^\\\.$/ {f=0} f' "$FILE" | wc -l)
  in_db=$(count "$TARGET" "SELECT COUNT(*) FROM $t" | tr -d '[:space:]')
  [ "$in_dump" -eq "$in_db" ] && mark="OK" || mark="РАСХОЖДЕНИЕ"
  echo "  $t: строк в копии $in_dump, в базе $TARGET $in_db -> $mark"
done
echo "  Сумма остатков в $TARGET: $(count "$TARGET" 'SELECT COALESCE(SUM(quantity),0) FROM products')"
if [ "${2:-}" = "--main" ]; then docker compose start app >/dev/null; wait_healthy; fi
