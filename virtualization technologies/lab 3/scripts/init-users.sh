#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
docker compose exec -T -u www-data nextcloud php occ user:setting vasilev settings display_name 'Vasilev Nikita Alekseevich'
if ! docker compose exec -T -u www-data nextcloud php occ user:info admakin >/dev/null 2>&1; then
  # Передаём пароль через stdin, не выводя его и не помещая в аргументы процесса хоста.
  python3 - <<'PY' | docker compose exec -T -u www-data nextcloud sh -c 'IFS= read -r OC_PASS; export OC_PASS; exec php occ user:add --password-from-env --display-name="Адмакин Максим Александрович" admakin'
from pathlib import Path
values=dict(line.split('=',1) for line in Path('.env').read_text().splitlines() if '=' in line and not line.startswith('#'))
print(values['TEACHER_PASSWORD'])
PY
fi
docker compose exec -T -u www-data nextcloud php occ user:list
