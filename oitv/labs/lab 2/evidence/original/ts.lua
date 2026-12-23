-- Время события из поля ts (ISO-8601).
function set_ts(tag, timestamp, record)
  local y, mo, d, h, mi, s, ms = string.match(record["ts"] or "", "^(%d+)-(%d+)-(%d+)T(%d+):(%d+):(%d+)%.?(%d*)")
  if not y then
    return 0, timestamp, record
  end
  local t = os.time({ year = tonumber(y), month = tonumber(mo), day = tonumber(d),
                      hour = tonumber(h), min = tonumber(mi), sec = tonumber(s) })
  local frac = 0
  if ms ~= "" then frac = tonumber("0." .. ms) end
  return 2, t + frac, record
end
