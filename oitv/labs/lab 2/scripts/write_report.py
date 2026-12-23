#!/usr/bin/env python3
"""Build the submission from saved API responses and untouched loadgen output."""
from datetime import datetime, timezone
import difflib
import json
from pathlib import Path
import re
import zipfile

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/'evidence'
read=lambda p:json.loads(p.read_text())
before=read(E/'loadgen_result.json')
after=read(E/'loadgen_after.json')
b=read(E/'before/summary.json')
a=read(E/'after/summary.json')
interim=read(E/'iterations/pool32/loadgen_after.json')
interim_summary=read(E/'iterations/pool32/telemetry/summary.json')
assert before['n_total']==after['n_total']==5599
assert before['seed_tag']==after['seed_tag']
assert b['gateway_errors']==before['n_5xx']
assert a['gateway_errors']==after['n_5xx']
assert b['users_affected_from_logs']==before['users_affected']
assert a['users_affected_from_logs']==after['users_affected']
assert len(b['trace_ids'])==3
def series(phase,name):
    return read(E/phase/('prom_'+name+'.json'))['data']['result']
def points(phase,name):
    return [(float(t),float(v)) for s in series(phase,name) for t,v in s['values'] if v not in ('NaN','+Inf','-Inf')]
def peak(phase,name):
    return max((v for t,v in points(phase,name)),default=0)
def stamp(seconds):
    return datetime.fromtimestamp(seconds,timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')
def trace(name,phase='before'):
    return read(E/phase/(name+'.json'))['data'][0]
failed=trace('trace-1')
success=trace('trace-success')
tags=lambda s:{t['key']:t['value'] for t in s.get('tags',[])}
pool_span=next(s for s in failed['spans'] if s['operationName']=='pg-pool.connect')
assert tags(pool_span).get('error') is True
assert not any('db.statement' in tags(s) for s in failed['spans'])
successful_services=sorted({p['serviceName'] for p in success['processes'].values()})
assert successful_services==['gateway','orders','payments']
logs=[x['message'] for x in read(E/'before/graylog_trace-1.json')['messages']]
order_log=next(m for m in logs if m['source']=='orders')
gateway_log=next(m for m in logs if m['source']=='gateway' and m['message']=='request')
parse=lambda s:datetime.fromisoformat(s.replace('Z','+00:00'))
naive_as_utc=parse(order_log['ts']).replace(tzinfo=timezone.utc)
offset=(naive_as_utc-parse(gateway_log['ts'])).total_seconds()
assert abs(offset-19800)<0.1
assert '946684800.' not in (E/'fluent-time-probe-before.txt').read_text()
assert '946684800.' in (E/'fluent-time-probe-after.txt').read_text()
after_logs=[x['message'] for x in read(E/'after/graylog_trace-1.json')['messages']]
after_orders=[m for m in after_logs if m['source']=='orders']
assert after_orders and all(m['ts'].endswith('Z') for m in after_orders)
assert all(abs((parse(m['ts'])-parse(m['timestamp'])).total_seconds())<0.002 for m in after_orders)

changes=[
 {'what':'.env: ORDERS_DB_POOL_MAX','old':'5','new':'32'},
 {'what':'.env: ORDERS_TZ','old':'Asia/Kolkata','new':'UTC'},
 {'what':'.env: ORDERS_LOG_TIME_MODE','old':'local_naive','new':'utc_iso'},
 {'what':'config/ts.lua: timestamp return code','old':'2 (timestamp ignored)','new':'1 (timestamp replaced); reject naive timestamps'},
 {'what':'docker-compose.yml: fluent-bit TZ','old':'implicit','new':'UTC'},
 {'what':'.env: USER_REPORT_SCORE_CACHE','old':'0 / отсутствует','new':'1'},
 {'what':'config/db/10-score-cache.sql: user_report','old':'повторный расчёт неизменяемого score при каждом cache miss','new':'точный score кэшируется по uid; orders_count остаётся текущим; для остальных uid сохранён исходный расчёт'},
]
ev=read(ROOT/'evidence.json')
ev.update(run_id=before['run_id'],first_error_time_utc=b['first_error_log']['ts'],
          users_affected=b['users_affected_from_logs'],failing_service='orders',
          root_cause_class='db_connection_pool',
          key_metric={'query':b['key_metric_query'],'peak_value':b['key_metric_peak']},
          trap_class='log_time_offset',trace_ids=b['trace_ids'],changes=changes)
(ROOT/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,indent=2)+'\n')

waiting=[x for x in points('before','pool_waiting') if x[1]>0]
first_wait=min(waiting)
peak_point=max(waiting,key=lambda x:x[1])
timeline=[
 (first_wait[0],'[metric]','Ресурсы / ПО',f'Первое наблюдаемое значение db_pool_waiting > 0: {first_wait[1]:g}; db_pool_max=5. Разрешение ряда — 5 с.','evidence/before/prom_pool_waiting.json'),
 (pool_span['startTime']/1e6,'[trace]','ПО',f'Начало pg-pool.connect упавшего checkout; ожидание {pool_span["duration"]/1000:.3f} мс заканчивается ошибкой, SQL spans отсутствуют.','evidence/before/trace-1.json'),
 (parse(b['first_error_log']['ts']).timestamp(),'[log]','Пользователи',f'Первый gateway 503: {b["first_error_log"]["path"]}, user_id={b["first_error_log"]["user_id"]}. За прогон пострадали 100 пользователей.','evidence/before/graylog_gateway_errors.json'),
 (peak_point[0],'[metric]','Ресурсы / ПО',f'Очередь пула достигает {peak_point[1]:g}; заняты все 5 соединений. Это максимум сохранённого range-запроса.','evidence/before/prom_pool_waiting.json'),
]
timeline.sort(key=lambda x:x[0])
timeline_md='\n'.join(f'| {stamp(t)} | {source} | {layer} | {event} [Данные]({file}) |' for t,source,layer,event,file in timeline)
trace_links='\n'.join(f'- [{tid}](http://localhost:16686/trace/{tid}) — [JSON](evidence/before/trace-{i}.json).' for i,tid in enumerate(b['trace_ids'],1))
ratio_before=100*before['n_5xx']/before['n_total']
ratio_after=100*after['n_5xx']/after['n_total']
improvement=100*(1-after['p95_ms']/before['p95_ms'])
change_md='\n'.join(f'| `{x["what"]}` | `{x["old"]}` | `{x["new"]}` |' for x in changes)
after_example=after_orders[0]
report=f'''# Отчёт по ЛР2. Корреляция логов, метрик и трейсов

Студент: **Васильев Никита Алексеевич, 366389, OTV1**.  
Стек: **Graylog + Prometheus + Jaeger**. Дата: **19 декабря 2026**. Все времена далее — UTC.

Первопричина исходного инцидента — недостаточная ёмкость пула PostgreSQL в `orders`: пять соединений удерживаются транзакциями во время 500-мс проверки заказа. Во всплеске очередь достигает **{b['key_metric_peak']:g}**, а получение соединения завершается timeout через 2 с. Финальное исправление сочетает увеличение пула до 32 и устранение повторного расчёта неизменяемого score при истечении history-кэша. При той же нагрузке получено **{after['n_5xx']} ошибок вместо {before['n_5xx']}**, p95 — **{after['p95_ms']} мс вместо {before['p95_ms']} мс**.

## 0. Стенд

macOS ARM64 / Apple M4, 16 GiB RAM; Docker Engine 29.1.3, Compose 2.40.3, Docker Linux VM — 7836 MiB. Приложение Node.js 20; PostgreSQL 16.4 (CPU limit 0.5), Redis 7.2, Graylog 5.2.7, OpenSearch 2.12.0, MongoDB 6.0.14, Prometheus 2.53.0, Jaeger 1.58.1, Fluent Bit 3.0.7, cAdvisor 0.49.1. Orders ограничен 512 MiB без swap. Исходная БД — 50000 строк, индекс `idx_orders_user_id` присутствует. [Preflight](evidence/preflight.txt), [готовность](evidence/compose-ready-before.txt), [Prometheus targets](evidence/prometheus-targets-before.json).

Все шесть targets Prometheus перед опытом имели `health=up`: gateway, orders, payments, cadvisor, postgres, redis. `vm.max_map_count=262144`; порты 3001, 8081, 9000, 9090, 16686 свободны. Ранее работавший пользовательский контейнер microshift не останавливался; фоновые службы и аппаратная случайность ограничивают точность сравнения задержек. Один прогон до/после доказывает результат на этом профиле, но не универсальную пропускную способность.

### Исправления подготовки

1. Первый `up --build` одновременно собирал три сервиса с общим тегом `lab2-app:local` и завершился `image already exists`. В [scripts/up.sh](scripts/up.sh) общий образ собирается один раз через `docker compose build orders postgres`, затем запускается `up --no-build`. [Исходный сбой](evidence/startup-first.txt).
2. PostgreSQL завершился с кодом 126: `00-init.sh: /bin/bash: bad interpreter: Permission denied` при выполнении файла с macOS bind mount. В [config/db/Dockerfile](config/db/Dockerfile) init-скрипт и SQL копируются внутрь образа с правами 0644; официальный entrypoint может source-ить неисполняемый `.sh`. После частичной инициализации сервер был healthy, но таблицы `orders` не было: `pg_isready` проверяет доступность сервера, не схему. Схема восстановлена явным `bash /docker-entrypoint-initdb.d/00-init.sh`; `up.sh` теперь проверяет `to_regclass('public.orders')` и инициализирует только отсутствующую схему. [Лог ошибки](evidence/postgres-startup-error.txt), [50000 строк](evidence/db-bootstrap.txt).
3. cAdvisor не видел Docker daemon через монтирование каталога `/var/run` macOS. Прямое подключение Docker socket было отклонено автоматической проверкой из-за доступа к управлению Docker. Сокет не подключён: удалён mount `/var/run`, включён `docker_only=false`; доступны raw cgroups/machine metrics без гарантированных Docker labels. Прикладные метрики, PostgreSQL/Redis exporters и cAdvisor target работают. Отсутствие Docker labels не использовалось как признак сбоя приложения. [Диагностика](evidence/cadvisor-startup-error.txt).

## 1. Источники и путь запроса

Успешный `POST /api/checkout` проходит **gateway → orders → payments**. `orders` выполняет `BEGIN`, `INSERT`, 500-мс проверку, `COMMIT`, вызов payments и `UPDATE`. PostgreSQL виден как SQL client spans сервиса orders, а не отдельный инструментированный сервер. Redis участвует в history, не в выбранном checkout. [Успешный trace](evidence/before/trace-success.json) содержит сервисы `{', '.join(successful_services)}`.

```mermaid
flowchart LR
  G[Gateway] --> O[Orders]
  O --> P[Payments]
  O --> DB[(PostgreSQL)]
  O --> R[(Redis: history)]
```

### Trace → log → metric

1. **Jaeger:** `GET http://localhost:16686/api/traces/{b['trace_ids'][0]}`. В упавшем checkout gateway и orders возвращают 503; `pg-pool.connect` длится **{pool_span['duration']/1000:.3f} мс**, имеет `error=true`. В этом конкретном trace нет `db.statement` и вызова payments: приложение не получило соединение и не отправило SQL в PostgreSQL. Это не утверждение обо всех ошибках прогона: другие запросы могли упасть позже. [Ответ Jaeger](evidence/before/trace-1.json).
2. **Graylog:** абсолютный поиск `trace_id:{b['trace_ids'][0]}`. Для request_id `{order_log['request_id']}` в orders: `{order_log['message']}`, error=`{order_log['error']}`; gateway: status=503, duration_ms={gateway_log['duration_ms']}. [Ответ Graylog](evidence/before/graylog_trace-1.json).
3. **Prometheus:** запрос `{b['key_metric_query']}` с параметром `time={b['metric_query_time']}` возвращает **{b['key_metric_peak']:g}**. `db_pool_in_use` достигает 5 при `db_pool_max=5`. [Ответ instant query](evidence/before/prom_pool_waiting_peak.json), [ряд in_use](evidence/before/prom_pool_in_use.json).

Во время всплеска `pg_stat_activity` показал **5 соединений idle in transaction / ClientRead**. Они ждут приложение, а не выполняют SQL на CPU. В коде это соответствует `await sleep(RISK_CHECK_MS)` внутри транзакции до `conn.release()`. Теоретическая ёмкость пяти таких слотов — около 10 checkout/s без учёта остальных запросов; профиль предлагает в среднем `42 × 0.45 = 18.9 checkout/s`, которым для одной только 500-мс проверки нужно примерно 9.45 соединения. Пул 5 недостаточен. [SQL snapshot](evidence/pg-activity-before.txt), [исходный код](app/orders/index.js).

Payments не является местом таймаута выбранного запроса. В before-метриках максимум очереди payments — {peak('before','payments_queue'):g}, максимум in-flight — {peak('before','payments_in_flight'):g} при concurrency 48. OOM не зарегистрирован (`oom=0`, `oom_kill=0`), поэтому уменьшение ошибок не объясняется устранением OOM. [Метрики payments](evidence/before/prom_payments_queue.json), [cgroup memory.events](evidence/orders-memory-events-before.txt).

Три реальных упавших trace:

{trace_links}

## 2. Incident timeline

Тикет генератора: первая ошибка около **{before['first_5xx_utc']}**. Самое раннее событие gateway в Graylog — **{b['first_error_log']['ts']}**, status 503, request_id `{b['first_error_log']['request_id']}`. В метриках используется шаг 5 с; их timestamps не дают миллисекундной точности возникновения очереди.

| Время UTC | Источник | Слой | Событие и свидетельство |
| --- | --- | --- | --- |
{timeline_md}

Исходные запросы API с полными временными границами: [before/queries.json](evidence/before/queries.json). По gateway-логам получены **{b['gateway_errors']} ответов 5xx** и **{b['users_affected_from_logs']} уникальных user_id**. Это совпадает с нетронутым результатом генератора. Его поле `n_5xx` также включает сетевые ошибки, но здесь итоговое количество совпало с числом HTTP 5xx в логах.

## 3. Расхождение между источниками

Класс: **log_time_offset**. Для одного trace и request_id:

| Поле | Значение до исправления |
| --- | --- |
| orders.ts | `{order_log['ts']}` — без смещения / Z |
| gateway.ts | `{gateway_log['ts']}` |
| orders.timestamp в Graylog | `{order_log['timestamp']}` |
| Разность orders.ts (если ошибочно считать UTC) и gateway.ts | {offset:.3f} с, около 5 ч 30 мин |

Причина — `ORDERS_TZ=Asia/Kolkata` вместе с `ORDERS_LOG_TIME_MODE=local_naive`. Локальная строка не содержит часового пояса; Jaeger и Prometheus используют UTC. Это потеря информации о зоне в представлении, а не доказанный сдвиг системных часов. Поиск только по локальной строке ts либо её трактовка как UTC ломает timeline и создаёт видимость отсутствия связанных событий.

Есть второй дефект: [исходная Lua-функция](evidence/original/ts.lua) возвращает `2, new_timestamp, record`. Код 2 меняет только record, поэтому рассчитанный timestamp игнорируется; Graylog timestamp до исправления фактически следует времени чтения tail, которое может отличаться от времени события при задержке доставки. Это объясняет, почему UI-время Graylog выглядит нормальным, хотя поле orders.ts смещено. [Контракт Lua callback Fluent Bit](https://docs.fluentbit.io/manual/data-pipeline/filters/lua).

Механизм проверен изолированно на записи `ts=2000-01-01T00:00:00.000Z`, отправленной **только в stdout**, не в Graylog: исходный фильтр оставляет текущую эпоху 2026, исправленный возвращает **946684800** (2000-01-01 UTC). [До](evidence/fluent-time-probe-before.txt), [после](evidence/fluent-time-probe-after.txt), [команда проверки](scripts/probe_time.py).

После исправления пример orders: `ts={after_example['ts']}`, Graylog `timestamp={after_example['timestamp']}`. Сохранённые события выбранного after-trace имеют явный `Z` и совпадают с event timestamp Graylog с точностью до миллисекунды. [Логи после исправления](evidence/after/graylog_trace-1.json).

## 4. Исправление и повторный прогон

| Файл / параметр | Было | Стало |
| --- | --- | --- |
{change_md}

Промежуточное увеличение пула до 32 уменьшило ошибки до **{interim['n_5xx']}**, но сохранило p95 **{interim['p95_ms']} мс** и очередь до **{interim_summary['key_metric_peak']:g}**. Первая оставшаяся ошибка — history 504 в **{interim['first_5xx_utc']}**, примерно через 126 с от начала измерения. В исходном коде HISTORY_TTL_SEC=120; после истечения кэша тяжёлый user_report вновь занимает соединения. В логах промежуточного опыта 215 предупреждений slow user_report (включая прогрев), максимальная длительность 11080 мс. Больший пул сам по себе не устранил работу, удерживающую соединения. [Промежуточный результат](evidence/iterations/pool32/loadgen_after.json), [history timeout trace](evidence/iterations/pool32/history-timeout-trace.json), [cache miss rate](evidence/iterations/pool32/cache-miss-rate.json), [логи](evidence/raw-pool32/orders.log).

Финальное исправление дополнительно сохраняет неизменяемый score по uid в `user_report_scores`. Он зависит только от uid и констант, не от содержимого orders. `orders_count` по-прежнему читается из актуальной таблицы; history TTL остаётся 120 с. Для uid вне подготовленного диапазона и NULL применяется исходный расчёт. Миграция сохраняет формулу и ответы API: сравнение с `user_report_uncached` дало **0 несовпадений для всех 100 пользователей**, а также для -1, 0, 101 и NULL. Дополнительно INSERT в откатываемой транзакции подтвердил, что orders_count увеличивается на 1, score остаётся прежним, оба результата совпадают с исходной функцией. [Миграция](config/db/10-score-cache.sql), [все пользователи](evidence/sql-equivalence-all-users.txt), [крайние случаи](evidence/sql-equivalence-edge-cases.txt), [проверка актуальности счётчика](evidence/sql-equivalence-live-count.txt). Предварительный расчёт выполняется при развёртывании вне измеряемой нагрузки и отражён в startup-final.txt; при изменении формулы или collation кэш нужно пересчитать.

Пул 32 создаёт запас относительно требуемых примерно десяти одновременных checkout и коротких запросов history/stats. `connectionTimeoutMillis=2000`, 500-мс проверка, таймаут gateway, ресурсы БД и нагрузка не изменялись: исправление увеличивает ёмкость пула и уменьшает удержание соединений повторяющейся CPU-работой, а не скрывает ошибку повышением таймаута. Это проверенная конфигурация для заданного профиля, не доказанный оптимальный размер пула для любого трафика.

Lua теперь возвращает код 1, отвергает неоднозначные timestamps без `Z` с отметкой `timestamp_parse_error`, а Fluent Bit явно запускается с `TZ=UTC`. До и после проверены одним и тем же искусственным событием. Исправления инфраструктуры запуска выполнены до baseline; пул и время исправлены перед промежуточным прогоном, SQL score cache — перед финальным. Все три прогона сохранены.

Для сопоставимости перед каждым after остановлены только приложения лабораторной, PostgreSQL восстановлен из первоначального [pg_dump](evidence/db-initial.dump), Redis очищен, in-memory cache receipts сброшен пересозданием orders. Повторно подтверждены **50000 исходных строк**. Старые файловые логи сохранены в `evidence/raw-before` и `evidence/raw-pool32`, затем очищены при остановленном Fluent Bit, чтобы его restart с Read_from_Head не переотправил старые события. Данные before в Graylog и Prometheus сохранены. [Восстановление промежуточного опыта](evidence/reset-for-after.txt), [финального](evidence/reset-final.txt), [проверка строк](evidence/db-restored-final.txt).

Во всех трёх опытах неизменны seed/profile, 100 пользователей, BASE_RPS=14, BURST_RPS=42, WARMUP_REQ=310, BURST_REQ=4956, TAIL_REQ=333, итого **5599** запросов открытой модели. Перед каждым прогоном штатный генератор дополнительно прогревает history по 100 пользователям; эти запросы не входят в 5599. `app/loadgen/` не изменялся; результаты созданы генератором и не редактировались. Перед финальным повтором исходный промежуточный loadgen_after.json скопирован в `evidence/iterations/pool32/`, затем штатный генератор записал новый after-результат.

| Метрика | Before | After |
| --- | ---: | ---: |
| Запросов | {before['n_total']} | {after['n_total']} |
| Ошибок по генератору / gateway-логам | {before['n_5xx']} | {after['n_5xx']} |
| Доля ошибок | {ratio_before:.2f}% | {ratio_after:.2f}% |
| Пострадавших пользователей | {before['users_affected']} | {after['users_affected']} |
| p95 генератора, мс | {before['p95_ms']} | {after['p95_ms']} |
| Пик db_pool_waiting | {b['key_metric_peak']:g} | {a['key_metric_peak']:g} |
| Размер пула | 5 | 32 |
| Пик db_pool_in_use | {peak('before','pool_in_use'):g} | {peak('after','pool_in_use'):g} |

p95 уменьшился на **{improvement:.2f}%**. Для сравнения использована одинаковая end-to-end метрика самого генератора, а не приближённый p95 гистограммы Prometheus с конечными buckets. [Before result](evidence/loadgen_result.json), [after result](evidence/loadgen_after.json), [after API snapshot](evidence/after/summary.json).

```mermaid
xychart-beta
  title "Ошибки из 5599 запросов"
  x-axis [Before, After]
  y-axis "Количество" 0 --> {max(before['n_5xx'],after['n_5xx'])+100}
  bar [{before['n_5xx']}, {after['n_5xx']}]
```

```mermaid
xychart-beta
  title "End-to-end p95"
  x-axis [Before, After]
  y-axis "Миллисекунды" 0 --> {max(before['p95_ms'],after['p95_ms'])+100}
  bar [{before['p95_ms']}, {after['p95_ms']}]
```

## 5. Выводы и обнаружение

Совпадение trace_id/request_id связало пользовательский 503 с ошибкой получения соединения, а pool gauges подтвердили исчерпание ресурса. Низкое число SQL spans у упавшего checkout не означает отсутствие обращения к слою данных: сбой произошёл ещё до отправки SQL. Нельзя объяснять такой timeout медленной оплатой или дорогим SQL, не проверив место ожидания. Исправление времени устраняет независимое препятствие расследованию, не являясь лечением 503.

Для обнаружения нужны метрики занятости/очереди пула, счётчики acquire timeout, HTTP 5xx и end-to-end latency; полезен отдельный histogram времени ожидания pool.connect. Структурные логи следует писать в UTC ISO-8601 с trace_id/request_id; в pipeline отдельно хранить event time и ingestion time, контролировать parse errors и задержку доставки. Ресурсный мониторинг должен различать raw cgroups и Docker labels. SDK traces и Graylog ingestion проверяются синтетическим успешным checkout.

Бонус: [config/alerts.yml](config/alerts.yml) задаёт alert на ожидание соединения при заполненном пуле и отдельный alert на gateway 5xx. При scrape/evaluation 5 с предупреждение не гарантирует обнаружение до первого 2-секундного timeout, но сокращает время до автоматического сигнала. Загрузка и проверка правил сохранены в `evidence/alerts-validation.txt`; результаты API — `evidence/prometheus-rules.json`.

Полные URL запросов — `evidence/before/queries.json` и `evidence/after/queries.json`. Подготовка, запуск и безопасная остановка описаны в [RUNBOOK.md](RUNBOOK.md). Метаданные результата — [evidence.json](evidence.json). Проверка `scripts/verify.sh` проверяет форму сдачи; содержательные сверки числа запросов, пользователей, ошибок, trace IDs и времени дополнительно выполнены генератором этого отчёта.
'''
(ROOT/'report.md').write_text(report)
print(json.dumps({'before_errors':before['n_5xx'],'after_errors':after['n_5xx'],
                  'before_p95':before['p95_ms'],'after_p95':after['p95_ms'],
                  'after_queue_peak':a['key_metric_peak']},ensure_ascii=False))
