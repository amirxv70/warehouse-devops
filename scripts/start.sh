#!/usr/bin/env bash
# Сборка и запуск инфраструктуры
source "$(dirname "$0")/common.sh"
docker compose up -d --build
wait_healthy
docker compose ps
