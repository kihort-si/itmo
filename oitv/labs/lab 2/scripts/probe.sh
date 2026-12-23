#!/usr/bin/env bash
# Counts traces as objects, not occurrences of traceID in nested spans.
python3 - <<'PY'
import base64
import json
import urllib.request
def get(url, auth=False):
    headers={'Accept':'application/json'}
    if auth:
        headers['Authorization']='Basic '+base64.b64encode(b'admin:admin').decode()
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=30) as r:
        return json.load(r)
logs=get('http://localhost:9000/api/search/universal/relative?query=*&range=86400&limit=1',True)
traces=get('http://localhost:16686/api/traces?service=gateway&limit=20')
metrics=get('http://localhost:9090/api/v1/query?query=sum(http_requests_total)')
print(json.dumps({'logs':logs['total_results'],'logs_range_seconds':86400,
 'traces':len(traces.get('data') or []),'traces_sample_limit':20,
 'metrics':len(metrics['data']['result'])}))
PY
