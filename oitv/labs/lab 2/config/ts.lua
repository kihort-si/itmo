-- Время события из поля ts (ISO-8601).
function set_ts(tag, timestamp, record)
  -- New events must be explicit UTC. Never silently treat a naive local time
  -- as UTC; keep ingestion time and mark malformed legacy records instead.
  if type(record["ts"]) ~= "string" or not string.match(record["ts"], "Z$") then
    record["timestamp_parse_error"] = true
    return 2, timestamp, record
  end
  local y, mo, d, h, mi, s, ms = string.match(record["ts"] or "", "^(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)%.?(%d*)")
  if not y then
    return 0, timestamp, record
  end
  local t = os.time({ year = tonumber(y), month = tonumber(mo), day = tonumber(d),
                      hour = tonumber(h), min = tonumber(mi), sec = tonumber(s) })
  local frac = 0
  if ms ~= "" then frac = tonumber("0." .. ms) end
  -- Fluent Bit: 1 replaces timestamp + record; 2 changes the record only.
  return 1, t + frac, record
end
