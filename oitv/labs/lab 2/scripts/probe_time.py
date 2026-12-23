#!/usr/bin/env python3
"""Isolated Fluent Bit timestamp probe: a fixed event, stdout only."""
import argparse
from pathlib import Path
import subprocess
import time

p=argparse.ArgumentParser()
p.add_argument('phase',choices=['before','after'])
a=p.parse_args()
root=Path(__file__).resolve().parents[1]
cmd=['docker','compose','run','--rm','-T','--no-deps','--name','lab2-time-probe',
     '--entrypoint','/fluent-bit/bin/fluent-bit','fluent-bit',
     '-i','dummy','-p','dummy={"ts":"2000-01-01T00:00:00.000Z","service":"test","message":"time_probe"}',
     '-p','samples=1','-F','lua','-p','script=/fluent-bit/etc/ts.lua',
     '-p','call=set_ts','-m','*','-o','stdout','-f','1']
with (root/'evidence'/('fluent-time-probe-'+a.phase+'.txt')).open('w') as f:
    process=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,cwd=root)
    time.sleep(6)
    subprocess.run(['docker','stop','-t','2','lab2-time-probe'],check=True,stdout=subprocess.DEVNULL)
    process.wait(timeout=30)
