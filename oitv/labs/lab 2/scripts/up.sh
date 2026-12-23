#!/usr/bin/env bash
# Сборка и запуск стенда; ждёт готовности всех сервисов (первый запуск 5-10 минут: скачивание образов, наполнение БД).
cd "$(dirname "$0")/.." || exit 1
mkdir -p evidence
# All three app services share one image tag. Build it once to avoid concurrent
# exports of the same tag in Compose Bake / Docker's containerd image store.
if ! docker compose build orders postgres; then
  echo "Не удалось собрать общий образ приложения" >&2
  exit 1
fi
if ! docker compose up -d --no-build --wait --wait-timeout 900; then
  echo "Стенд не поднялся. Диагностика: docker compose ps; docker compose logs <сервис>" >&2
  docker compose ps
  exit 1
fi
# A failed first init can leave a healthy PostgreSQL cluster without the schema.
# Recover only the missing schema; never reset an existing populated database.
schema=$(docker compose exec -T postgres psql -U app -d shop -tAc "SELECT to_regclass('public.orders')") || exit 1
if [ -z "$schema" ]; then
  docker compose exec -T postgres bash /docker-entrypoint-initdb.d/00-init.sh || exit 1
fi
score_cache=$(sed -n 's/^USER_REPORT_SCORE_CACHE=//p' .env | tr -d '\r')
if [ "$score_cache" = "1" ]; then
  users=$(sed -n 's/^USERS=//p' .env | tr -d '\r')
  docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -v users="$users" -U app -d shop -f /sql/10-score-cache.sql || exit 1
fi
bash scripts/post_up.sh        # настройка интерфейса логов (зависит от стека)
echo "Стенд готов. Адреса интерфейсов: см. variant.md"
