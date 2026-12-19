#!/usr/bin/env python3
"""Настройка VBoxAuthSimple. Запускать только после согласования изменения аутентификации хоста."""
from pathlib import Path
import secrets
import hashlib
import subprocess
import shutil
import os

os.chdir(Path(__file__).resolve().parent.parent)
p = Path('.env.vbox')
backup = Path('data/backup/env.vbox.before-app-auth')
if backup.exists():
    raise SystemExit('Резервная копия уже существует; прежние настройки не перезаписаны.')
backup.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(p, backup)
backup.chmod(0o600)
password = secrets.token_hex(32)
username = 'lab3-vasilev'
hashvalue = hashlib.sha256(password.encode()).hexdigest()
subprocess.run(['VBoxManage', 'setextradata', 'global', 'VBoxAuthSimple/users/' + username, hashvalue], check=True)
subprocess.run(['VBoxManage', 'setproperty', 'websrvauthlibrary', 'VBoxAuthSimple'], check=True)
p.write_text('# Отдельный пароль SOAP-сервиса; не пароль macOS. Не публиковать.\nVBOX_HOSTPORT=host.docker.internal:18083\nVBOX_USER=' + username + '\nVBOX_PASSWORD=' + password + '\n')
p.chmod(0o600)
print('Настроен SOAP-пользователь lab3-vasilev. Пароль сохранён только в .env.vbox.')
