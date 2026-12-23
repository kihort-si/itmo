#!/usr/bin/env bash
# Ждёт готовности Graylog и создаёт вход GELF TCP (порт 12201), на который Fluent Bit отправляет логи приложения.
auth="admin:admin"
echo -n "Ожидание Graylog"
for _ in $(seq 1 90); do
  curl -s http://localhost:9000/api/system/lbstatus 2>/dev/null | grep -q ALIVE && break
  echo -n "."; sleep 2
done
echo
if curl -s -u "$auth" http://localhost:9000/api/system/inputs | grep -q '"title":"app-gelf"'; then
  echo "Вход GELF уже существует"
else
  curl -s -o /dev/null -w "Создание входа GELF: HTTP %{http_code}\n" -u "$auth" -X POST http://localhost:9000/api/system/inputs \
    -H 'X-Requested-By: cli' -H 'Content-Type: application/json' \
    -d '{"title":"app-gelf","type":"org.graylog2.inputs.gelf.tcp.GELFTCPInput","global":true,"configuration":{"bind_address":"0.0.0.0","port":12201,"recv_buffer_size":1048576,"tls_enable":false,"use_null_delimiter":true,"max_message_size":2097152,"override_source":null,"decompress_size_limit":8388608,"tcp_keepalive":false,"tls_client_auth":"disabled"}}'
fi
