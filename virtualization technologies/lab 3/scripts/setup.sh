#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -f .env ]; then
  umask 077
  cp .env.example .env
  python3 - <<'PY'
from pathlib import Path
import secrets
p=Path('.env')
s=p.read_text()
for marker in ('replace_with_random_password','replace_with_another_random_password','replace_with_admin_password','replace_with_teacher_password'):
    s=s.replace(marker,secrets.token_hex(24))
p.write_text(s)
PY
fi
mkdir -p data/html data/DB data/NextCloud evidence
cp web/index.html data/html/index.html
printf '%s\n' 'Готово. Пароли сохранены в .env. Запуск: docker compose up -d --build'
