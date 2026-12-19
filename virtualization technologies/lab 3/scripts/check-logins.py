#!/usr/bin/env python3
"""Проверка авторизации Nextcloud без вывода паролей."""
from pathlib import Path
from base64 import b64encode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parent.parent
values = dict(line.split('=', 1) for line in (root / '.env').read_text().splitlines()
              if '=' in line and not line.startswith('#'))
for port in (8088, 2022):
    for user, key in ((values['NEXTCLOUD_ADMIN_USER'], 'NEXTCLOUD_ADMIN_PASSWORD'),
                      ('admakin', 'TEACHER_PASSWORD')):
        token = b64encode(f'{user}:{values[key]}'.encode()).decode()
        request = Request(f'http://localhost:{port}/remote.php/dav/files/{user}/',
                          method='PROPFIND',
                          headers={'Authorization': f'Basic {token}', 'Depth': '0'})
        with urlopen(request, timeout=30) as response:
            body = response.read()
            if response.status != 207:
                raise RuntimeError(f'{port}/{user}: HTTP {response.status}')
            if ET.fromstring(body).tag != '{DAV:}multistatus':
                raise RuntimeError(f'{port}/{user}: unexpected DAV response')
            print(f'port={port} user={user}: authenticated, WebDAV HTTP 207')
