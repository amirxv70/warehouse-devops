#!/usr/bin/env bash
# Резервная копия базы PostgreSQL в каталог backups/ (хранятся 7 последних копий)
source "$(dirname "$0")/common.sh"
KEEP=7
mkdir -p backups
FILE="backups/warehouse_$(date +%Y%m%d_%H%M%S).sql"
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner > "$FILE"
if [ ! -s "$FILE" ] || ! grep -q "PostgreSQL database dump complete" "$FILE"; then
  echo "[FAIL] Копия не создана или неполная: $FILE"; rm -f "$FILE"; exit 1
fi
sha256sum "$FILE" > "$FILE.sha256"
echo "[OK] Создана копия $FILE ($(du -h "$FILE" | cut -f1)), SHA-256: $(cut -c1-16 "$FILE.sha256")..."
# ротация: удаляем старые копии сверх KEEP
ls -1t backups/warehouse_*.sql | tail -n +$((KEEP + 1)) | while read -r old; do
  rm -f "$old" "$old.sha256"; echo "[ROTATE] Удалена старая копия $old"
done
