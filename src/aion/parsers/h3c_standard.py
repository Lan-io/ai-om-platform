"""H3C Comware parsers for the standard profile (self-written, no ntc)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

# Cap recent log/trap excerpts only. Active alarms are kept in full.
_SAMPLE_LIMIT = 8

_MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

# %Aug 14 08:43:20:084 2026 hostname MSG
_H3C_LOG_TS_RE = re.compile(
    r"%?(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<hh>\d{2}):(?P<mm>\d{2}):(?P<ss>\d{2})(?::(?P<ms>\d+))?\s+"
    r"(?P<year>\d{4})",
    re.IGNORECASE,
)

# 16:38:34 bj Fri 08/14/2026
_H3C_CLOCK_RE = re.compile(
    r"^(?P<hh>\d{2}):(?P<mi>\d{2}):(?P<ss>\d{2})\s+"
    r"(?P<tzname>\S+)\s+\S+\s+"
    r"(?P<month>\d{1,2})/(?P<day>\d{1,2})/(?P<year>\d{4})"
)

_TZ_ADD_RE = re.compile(
    r"Time\s*Zone\s*:\s*(\S+)\s+add\s+(\d{2}):(\d{2}):(\d{2})",
    re.IGNORECASE,
)

_IRF_MEMBER_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<priority>\d+)\s+(?P<p1>\S+)\s+(?P<p2>\S+)\s*$"
)

_PWR_RE = re.compile(
    r"^Power\s+(?P<id>\d+)\s+State:\s+(?P<state>\S+)",
    re.IGNORECASE,
)

_FAN_RE = re.compile(
    r"^Fan(?:\s+Frame)?\s+(?P<id>\d+)\s+State:\s+(?P<state>\S+)",
    re.IGNORECASE,
)

# 0     hotspot 1 35 0      80       97     NA
_TEMP_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<sensor>hotspot|inflow|outflow)\s+"
    r"(?P<sid>\d+)\s+(?P<temp>-?\d+)\s+(?P<lower>-?\d+)\s+"
    r"(?P<warning>-?\d+)\s+(?P<alarm>-?\d+)",
    re.IGNORECASE,
)

_ALARM_DATA_RE = re.compile(
    r"^(?P<slot>\S+)\s+(?P<cpu>\S+)\s+(?P<level>\S+)\s+(?P<info>.+)$"
)


def parse_h3c_standard(
    raw_outputs: dict[str, str],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Parse H3C standard raw outputs into stack / environment / alarms / clock.

    Missing or unparseable fields become null / [] / 0; never raises.
    IRF maps to stack with stack_type='irf'.
    H3C clock and log timestamps are parsed so 24h filtering works.
    """
    outputs = raw_outputs or {}
    stack = _parse_stack(outputs)
    environment = _parse_environment(outputs)
    clock = _parse_clock(outputs)
    ref = now
    if ref is None:
        ref = _datetime_from_device_time(clock.get("device_time"))
    if ref is None:
        ref = datetime.now().astimezone()
    elif ref.tzinfo is None:
        tz = _tz_from_clock(clock) or timezone(timedelta(hours=8))
        ref = ref.replace(tzinfo=tz)
    alarms = _parse_alarms(outputs, ref=ref)
    return {
        "stack": stack,
        "environment": environment,
        "alarms": alarms,
        "clock": clock,
    }


def _text(outputs: dict[str, str], name: str) -> str:
    value = outputs.get(name)
    return value if isinstance(value, str) else ""


def _parse_stack(outputs: dict[str, str]) -> dict[str, Any]:
    cfg = _text(outputs, "irf_configuration")
    irf = _text(outputs, "irf")
    source = "irf_configuration" if cfg.strip() else ("irf" if irf.strip() else None)
    text = cfg if cfg.strip() else irf
    members = _parse_irf_members(text)
    if members:
        return {"stack_type": "irf", "members": members, "raw_source": source}
    if text.strip():
        return {"stack_type": "irf", "members": [], "raw_source": source}
    return {"stack_type": None, "members": [], "raw_source": None}


def _parse_irf_members(text: str) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("member"):
            continue
        m = _IRF_MEMBER_RE.match(line)
        if not m:
            continue
        members.append(
            {
                "chassis_id": int(m.group("id")),
                "role": None,
                "priority": int(m.group("priority")),
                "irf_port1": m.group("p1"),
                "irf_port2": m.group("p2"),
            }
        )
    return members


def _parse_environment(outputs: dict[str, str]) -> dict[str, Any]:
    power_text = _text(outputs, "power") or _text(outputs, "power_supply")
    return {
        "power": _parse_power(power_text),
        "fans": _parse_fans(_text(outputs, "fan")),
        "temperature": _parse_temperature(
            _text(outputs, "environment"),
            source="environment" if _text(outputs, "environment").strip() else None,
        ),
    }


def _parse_power(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _PWR_RE.match(raw.strip())
        if not m:
            continue
        state = m.group("state")
        online = "Absent" if state.lower() == "absent" else "Present"
        items.append(
            {
                "chassis": None,
                "id": f"PWR{m.group('id')}",
                "online": online,
                "mode": None,
                "state": state,
                "role": None,
            }
        )
    present = sum(1 for i in items if i["online"] == "Present")
    supplying = sum(1 for i in items if str(i["state"]).lower() == "normal")
    return {
        "present": present,
        "supplying": supplying,
        "count": len(items),
        "items": items,
    }


def _parse_fans(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _FAN_RE.match(raw.strip())
        if not m:
            continue
        state = m.group("state")
        online = "Absent" if state.lower() == "absent" else "Present"
        items.append(
            {
                "chassis": None,
                "id": f"FAN{m.group('id')}",
                "online": online,
                "speed": None,
                "mode": None,
                "state": state,
            }
        )
    present = sum(1 for i in items if i["online"] == "Present")
    return {"present": present, "count": len(items), "items": items}


def _parse_temperature(text: str, *, source: str | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _TEMP_RE.match(raw.strip())
        if not m:
            continue
        current = int(m.group("temp"))
        warning = int(m.group("warning"))
        alarm = int(m.group("alarm"))
        if current >= alarm:
            status = "Alarm"
        elif current >= warning:
            status = "Warning"
        else:
            status = "Normal"
        items.append(
            {
                "chassis": None,
                "slot": int(m.group("slot")),
                "sensor": f"{m.group('sensor')} {m.group('sid')}",
                "status": status,
                "current_c": current,
                "upper_c": warning,
            }
        )
    currents = [i["current_c"] for i in items]
    abnormal = sum(1 for i in items if i["status"] != "Normal")
    return {
        "source": source,
        "count": len(items),
        "abnormal": abnormal,
        "max_c": max(currents) if currents else None,
        "items": items,
    }


def _parse_alarms(outputs: dict[str, str], *, ref: datetime) -> dict[str, Any]:
    active_lines = _alarm_lines(_text(outputs, "alarm"))
    trap_lines = _buffer_event_lines(_text(outputs, "trapbuffer"))
    log_lines = _buffer_event_lines(_text(outputs, "logbuffer"))

    default_tz = ref.tzinfo or timezone(timedelta(hours=8))
    parsed_any = False
    recent: list[str] = []
    for line in log_lines + trap_lines:
        ts = parse_h3c_log_timestamp(line, default_tz)
        if ts is None:
            continue
        parsed_any = True
        if ts >= ref - timedelta(hours=24):
            recent.append(line)

    # 24h sample prefers logs; traps counted separately.
    recent_logs: list[str] = []
    log_parsed = False
    for line in log_lines:
        ts = parse_h3c_log_timestamp(line, default_tz)
        if ts is None:
            continue
        log_parsed = True
        if ts >= ref - timedelta(hours=24):
            recent_logs.append(line)

    if log_lines and not log_parsed:
        time_filter = "none"
        recent_count = 0
        sample: list[str] = []
    else:
        time_filter = "parsed" if (log_parsed or parsed_any) else "none"
        recent_count = len(recent_logs)
        sample = recent_logs[:_SAMPLE_LIMIT]

    return {
        "active_count": len(active_lines),
        "max_severity": _max_severity(active_lines),
        "active_sample": active_lines,
        "trap_count": len(trap_lines),
        "log_count": len(log_lines),
        "recent_log_count": len(log_lines),
        "recent_log_last_24h_count": recent_count,
        "recent_log_sample": sample,
        "time_filter": time_filter,
    }


def _alarm_lines(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    if re.search(r"\bNO\s+alarm\b", text, re.I):
        return []
    lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or set(line) <= set("-*="):
            continue
        if re.match(r"^Slot\s+CPU\s+Level\s+Info", line, re.I):
            continue
        if re.search(
            r"(unrecognized command|incomplete command|wrong parameter)",
            line,
            re.I,
        ):
            continue
        if _ALARM_DATA_RE.match(line):
            lines.append(line)
    return lines


def _max_severity(lines: list[str]) -> str | None:
    order = ("EMERGENCY", "ALERT", "CRITICAL", "ERROR", "WARNING", "NOTICE", "INFO")
    found: set[str] = set()
    for line in lines:
        m = _ALARM_DATA_RE.match(line)
        if m:
            found.add(m.group("level").upper())
    for level in order:
        if level in found:
            return level
    return None


def _buffer_event_lines(text: str) -> list[str]:
    events: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _H3C_LOG_TS_RE.search(line):
            events.append(line)
    return events


def parse_h3c_log_timestamp(line: str, default_tz: Any = None) -> datetime | None:
    """Parse H3C log/trap timestamps. Public for unit tests."""
    m = _H3C_LOG_TS_RE.search(line)
    if not m:
        return None
    mon = _MONTHS.get(m.group("mon")[:1].upper() + m.group("mon")[1:].lower())
    if mon is None:
        return None
    tz = default_tz or timezone(timedelta(hours=8))
    try:
        return datetime(
            int(m.group("year")),
            mon,
            int(m.group("day")),
            int(m.group("hh")),
            int(m.group("mm")),
            int(m.group("ss")),
            tzinfo=tz,
        )
    except ValueError:
        return None


def parse_h3c_clock_line(text: str) -> datetime | None:
    """Parse H3C ``display clock`` first line. Public for unit tests."""
    tz = timezone(timedelta(hours=8))
    add = _TZ_ADD_RE.search(text)
    if add:
        tz = timezone(
            timedelta(hours=int(add.group(2)), minutes=int(add.group(3)))
        )
    for raw in text.splitlines():
        m = _H3C_CLOCK_RE.match(raw.strip())
        if not m:
            continue
        try:
            return datetime(
                int(m.group("year")),
                int(m.group("month")),
                int(m.group("day")),
                int(m.group("hh")),
                int(m.group("mi")),
                int(m.group("ss")),
                tzinfo=tz,
            )
        except ValueError:
            return None
    return None


def _parse_clock(outputs: dict[str, str]) -> dict[str, Any]:
    clock_text = _text(outputs, "clock")
    ntp_text = _text(outputs, "ntp")
    ntp_svc = _text(outputs, "ntp_service")
    ntp_used = ntp_text.strip() or ntp_svc.strip()

    parsed = parse_h3c_clock_line(clock_text)
    device_time = None
    timezone_name = None
    if parsed is not None:
        device_time = parsed.strftime("%Y-%m-%d %H:%M:%S%z")
        # +0800 -> +08:00
        if device_time and len(device_time) >= 5 and device_time[-5] in "+-":
            device_time = f"{device_time[:-2]}:{device_time[-2:]}"
    add = _TZ_ADD_RE.search(clock_text)
    if add:
        timezone_name = f"{add.group(1)}+{add.group(2)}:{add.group(3)}"
    elif parsed is not None:
        timezone_name = "UTC+08:00"

    synced: bool | None = None
    if ntp_used:
        lower = ntp_used.lower()
        if re.search(r"unsynchron", lower):
            synced = False
        elif re.search(r"\bsynchron", lower):
            synced = True

    detail = None
    if ntp_used:
        status = _kv_line(ntp_used, r"clock status")
        stratum = _kv_line(ntp_used, r"clock stratum")
        ref = _kv_line(ntp_used, r"reference clock ID")
        bits: list[str] = []
        if status:
            bits.append(status)
        if stratum:
            bits.append(f"stratum={stratum}")
        if ref:
            bits.append(f"ref={ref}")
        detail = "; ".join(bits) if bits else ntp_used.strip().splitlines()[0][:200]

    return {
        "device_time": device_time,
        "timezone": timezone_name,
        "ntp_synchronized": synced,
        "ntp_detail": detail,
    }


def _kv_line(text: str, key: str) -> str | None:
    m = re.search(rf"{key}\s*:\s*(.+)$", text, re.I | re.M)
    if not m:
        return None
    return m.group(1).strip()


def _tz_from_clock(clock: dict[str, Any]) -> timezone | None:
    name = clock.get("timezone")
    if not isinstance(name, str):
        return None
    m = re.search(r"\+(\d{2}):(\d{2})", name)
    if not m:
        return None
    return timezone(timedelta(hours=int(m.group(1)), minutes=int(m.group(2))))


def _datetime_from_device_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    m = re.match(
        r"(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})([+-]\d{2}:\d{2})?",
        value.strip(),
    )
    if not m:
        return None
    tz = timezone(timedelta(hours=8))
    if m.group(3):
        sign = 1 if m.group(3)[0] == "+" else -1
        hh, mm = m.group(3)[1:].split(":")
        tz = timezone(sign * timedelta(hours=int(hh), minutes=int(mm)))
    try:
        dt = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return dt.replace(tzinfo=tz)
