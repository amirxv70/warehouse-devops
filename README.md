# Информационная система управления складом

СРО №15 «Комплексное применение инструментов DevOps в информационных системах», вариант 5.
Студент: **Ашим Амир Адилетович**.

Учебный прототип системы учёта товаров, поступлений и списаний с полным DevOps-циклом:
Git, Docker, Docker Compose, GitHub Actions, автотесты, мониторинг, резервное копирование.

## Возможности

- справочник товаров (артикул, наименование, единица измерения, остаток), поиск по названию и артикулу;
- поступление товара на склад (увеличение остатка);
- списание товара с проверкой остатка: списать больше, чем есть, нельзя (HTTP 409);
- журнал движений по каждому товару и по складу в целом;
- веб-страница с остатками и последними движениями, товары с остатком меньше 20 подсвечиваются;
- `/health` (проверка приложения и базы) и `/metrics` (метрики в формате Prometheus).

## Архитектура

```
 Пользователь / curl / CI
          │ HTTP :8000
          ▼
 ┌─────────────────────────┐        сеть backend         ┌──────────────────────────┐
 │ warehouse-app           │ ─────────────────────────▶ │ warehouse-db             │
 │ Python 3.12, Flask,     │   DATABASE_URL (из .env)    │ PostgreSQL 16            │
 │ Gunicorn, пользователь  │                             │ том pgdata (данные)      │
 │ appuser (не root)       │                             │ healthcheck pg_isready   │
 └─────────────────────────┘                             └──────────────────────────┘
          │ stdout (логи)                                           │ pg_dump
          ▼                                                          ▼
   docker compose logs, monitor.sh                        backups/warehouse_*.sql
```

## Структура репозитория

| Путь | Назначение |
|---|---|
| `app/main.py` | веб-приложение и REST API |
| `app/db.py` | работа с базой (PostgreSQL в Docker, SQLite в тестах) |
| `app/templates/index.html` | страница с остатками |
| `tests/` | автотесты pytest (14 тестов бизнес-логики) |
| `Dockerfile` | образ приложения (непривилегированный пользователь, HEALTHCHECK) |
| `docker-compose.yml` | приложение + PostgreSQL, том `pgdata`, сеть `backend` |
| `.env.example` | пример переменных окружения (сам `.env` в Git не попадает) |
| `.github/workflows/ci.yml` | CI/CD: flake8, pytest, сборка образа, развёртывание, smoke-тесты, backup/restore |
| `scripts/` | Bash-скрипты управления инфраструктурой |

## Запуск

Нужны Docker Desktop (или Docker Engine) и Git Bash (на Windows).

```bash
cp .env.example .env              # при первом запуске (start.sh сделает это сам)
bash scripts/start.sh             # сборка и запуск, ожидание готовности
# открыть http://localhost:8000
bash scripts/smoke_test.sh        # проверка основных функций через API
bash scripts/monitor.sh           # состояние контейнеров, ресурсы, метрики, анализ логов
bash scripts/simulate_failure.sh  # отказ базы данных и восстановление
bash scripts/backup.sh            # резервная копия базы в backups/
bash scripts/restore.sh           # восстановление последней копии в тестовую базу и проверка
bash scripts/stop.sh              # остановка (данные сохраняются в томе pgdata)
bash scripts/restart.sh           # перезапуск приложения без остановки базы
```

Те же действия вручную: `docker compose up -d`, `docker compose ps`, `docker compose logs app`,
`docker stats`, `docker compose restart app`, `docker compose down`.

## Примеры API

```bash
curl http://localhost:8000/api/products
curl -X POST http://localhost:8000/api/products -H "Content-Type: application/json" \
     -d '{"sku":"TNR-1","name":"Тонер","unit":"шт"}'
curl -X POST http://localhost:8000/api/products/1/receipt  -H "Content-Type: application/json" -d '{"quantity":10}'
curl -X POST http://localhost:8000/api/products/1/writeoff -H "Content-Type: application/json" -d '{"quantity":3}'
curl http://localhost:8000/api/products/1/movements
```

## Тесты

```bash
pip install -r requirements-dev.txt
flake8 && pytest -v
```

## Безопасность

- пароли только в `.env`, файл в `.gitignore`; в репозитории лишь `.env.example`;
- приложение в контейнере работает от пользователя `appuser` (UID 10001), не от root;
- файловая система контейнера приложения только для чтения, `no-new-privileges`;
- база данных не публикует порт наружу, доступна только из сети `backend`;
- ограничение размера логов (`max-size: 10m`, `max-file: 3`).
