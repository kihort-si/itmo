#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker compose config --quiet
docker compose ps
curl --fail --silent http://localhost:8080/ | grep 'Vasilev'
curl --fail --silent http://localhost:8088/status.php
printf '\n'
curl --fail --silent http://localhost:2022/status.php
printf '\n'
docker compose exec -T -u www-data nextcloud php occ status
docker compose exec -T db sh -c 'mariadb -u"$MARIADB_USER" -p"$MARIADB_PASSWORD" -e "SELECT DATABASE(); SHOW DATABASES;" "$MARIADB_DATABASE"'
