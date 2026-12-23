#!/usr/bin/env python3
"""Read telemetry APIs and preserve raw evidence; never edits loadgen artifacts."""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import urllib.parse
import urllib.request
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser()
p.add_argument('phase', choices=['before', 'after'])
a = p.parse_args()
out = ROOT/'evidence'/a.phase
out.mkdir(parents=True, exist_ok=True)
load = json.loads((ROOT/'evidence'/('loadgen_result.json' if a.phase=='before' else 'loadgen_after.json')).read_text())
parse = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
iso = lambda d: d.isoformat(timespec='milliseconds').replace('+00:00','Z')
start, end = parse(load['start_utc']), parse(load['end_utc'])
queries = []
def request(name, base, params=None, auth=False):
    url = base + ('?'+urllib.parse.urlencode(params) if params else '')
    headers = {'Accept':'application/json', 'X-Requested-By':'lab2-evidence'}
    if auth:
        headers['Authorization']='Basic '+base64.b64encode(b'admin:admin').decode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
            data=json.load(r)
    except urllib.error.HTTPError as e:
        (out/(name+'-error.txt')).write_bytes(e.read())
        raise
    (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))
    queries.append({'file':name+'.json','url':url})
    (out/'queries.json').write_text(json.dumps(queries,ensure_ascii=False,indent=2))
    return data
def logs(name, query, limit=10000):
    return request(name, 'http://localhost:9000/api/search/universal/absolute',
        {'query':query, 'from':iso(start-timedelta(seconds=2)),
         'to':iso(end+timedelta(seconds=10)), 'limit':limit, 'sort':'timestamp:asc'}, True)
errors=logs('graylog_gateway_errors','source:gateway AND status:[500 TO 599]')
messages=[x['message'] for x in errors.get('messages',[])]
assert len(messages)==errors.get('total_results',0), 'Error log query truncated'
checkout=[m for m in messages if m.get('path')=='/api/checkout']
selected=[]
for m in checkout+messages:
    tid=m.get('trace_id')
    if tid and tid not in selected:
        selected.append(tid)
    if len(selected)==3:break
if not selected:
    success=logs('graylog_success_sample','source:gateway AND path:"/api/checkout" AND status:201',10)
    selected=list(dict.fromkeys(m['message']['trace_id'] for m in success.get('messages',[]) if m['message'].get('trace_id')))[:3]
traces=[]
for i, tid in enumerate(selected,1):
    traces.append(request('trace-%d'%i,'http://localhost:16686/api/traces/'+tid))
    # With the provided Lua callback (return 2), Graylog's timestamp is ingestion
    # time. The source's timezone defect remains visible in the raw ts field.
    logs('graylog_trace-%d'%i,'trace_id:'+tid,1000)
request('jaeger_services','http://localhost:16686/api/services')
success=logs('graylog_checkout_success','source:gateway AND path:"/api/checkout" AND status:201',1)
if success.get('messages'):
    tid=success['messages'][0]['message'].get('trace_id')
    if tid:
        request('trace-success','http://localhost:16686/api/traces/'+tid)
window=math.ceil((end-start).total_seconds()+12)
metric_queries={
    'pool_waiting':'db_pool_waiting{job="orders"}',
    'pool_in_use':'db_pool_in_use{job="orders"}',
    'pool_max':'db_pool_max{job="orders"}',
    'request_rate':'sum by (service) (rate(http_requests_total[15s]))',
    'http_errors':'sum by (service,status) (rate(http_requests_total{status=~"5.."}[30s]))',
    'latency_p95':'histogram_quantile(0.95,sum by (service,le) (rate(http_request_duration_seconds_bucket[30s])))',
    'up':'up',
    'payments_queue':'payments_queue_length',
    'payments_in_flight':'payments_in_flight',
    'orders_memory':'process_resident_memory_bytes{service="orders"}',
    'postgres_connections':'pg_stat_database_numbackends{datname="shop"}',
    'redis_evictions':'redis_evicted_keys_total',
    'cgroup_memory':'container_memory_working_set_bytes{job="cadvisor"}',
}
for name, query in metric_queries.items():
    request('prom_'+name,'http://localhost:9090/api/v1/query_range',
        {'query':query,'start':(start-timedelta(seconds=2)).timestamp(),
         'end':(end+timedelta(seconds=10)).timestamp(),'step':5})
peak_query='max_over_time(db_pool_waiting{job="orders"}[%ds])'%window
peak=request('prom_pool_waiting_peak','http://localhost:9090/api/v1/query',
    {'query':peak_query,'time':(end+timedelta(seconds=10)).timestamp()})
peak_value=max((float(x['value'][1]) for x in peak['data']['result']),default=0)
summary={'phase':a.phase,'run_id':load['run_id'],'trace_ids':selected,
         'gateway_errors':len(messages),
         'users_affected_from_logs':len({m['user_id'] for m in messages if 'user_id' in m}),
         'first_error_log':messages[0] if messages else None,
         'key_metric_query':peak_query,'key_metric_peak':peak_value,
         'metric_query_time':iso(end+timedelta(seconds=10))}
(out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
