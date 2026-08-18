"""Huawei VRP parsers for the standard profile (self-written, no ntc)."""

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

# #Aug 15 2025 22:41:27+08:00  or  Aug 14 2026 14:31:23+08:00
_LOG_TS_RE = re.compile(
    r"(?:^|#)"
    r"(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
    r"(?P<day>\d{1,2})\s+(?P<year>\d{4})\s+"
    r"(?P<hh>\d{2}):(?P<mm>\d{2}):(?P<ss>\d{2})"
    r"(?P<tz>[+-]\d{2}:\d{2})?",
    re.IGNORECASE,
)

_ISO_TS_RE = re.compile(
    r"(?P<date>\d{4}-\d{2}-\d{2})\s+"
    r"(?P<time>\d{2}:\d{2}:\d{2})"
    r"(?P<tz>[+-]\d{2}:\d{2})?"
)

_CHASSIS_RE = re.compile(r"Chassis\s+(\d+)", re.IGNORECASE)

_CSS_MEMBER_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<enable>On|Off)\s+"
    r"(?P<role>Master|Standby|Slave)\s+(?P<mode>\S+)\s+"
    r"(?P<priority>\d+)\s+(?P<force>On|Off)\s*$",
    re.IGNORECASE,
)

_STACK_MEMBER_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<role>Master|Standby|Slave|Member)\b",
    re.IGNORECASE,
)

_PWR_RE = re.compile(
    r"^(?P<id>PWR\d+)\s+(?P<online>Present|Absent)\s+"
    r"(?P<mode>\S+)\s+(?P<state>\S+)",
    re.IGNORECASE,
)

_FAN_RE = re.compile(
    r"^(?P<id>FAN\d+)\s+\S+\s+(?P<online>Present|Absent)\s+"
    r"(?P<register>\S+)\s+(?P<speed>\d+%)",
    re.IGNORECASE,
)

# S5720 box: "0     1       Present   Normal    30%       Auto"
_FAN_SLOT_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<fanid>\d+)\s+(?P<online>Present|Absent)\s+"
    r"(?P<status>\S+)\s+(?P<speed>\d+%)",
    re.IGNORECASE,
)

# Sensor may be a number (S12700E) or NA (S5720). Status must be a health word
# so health voltage rows (V09_A 0.9016) are not treated as °C.
_TEMP_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<card>\S+)\s+(?P<sensor>\S+)\s+"
    r"(?P<status>Normal|Abnormal|Minor|Major|Fatal)\s+"
    r"(?P<current>-?\d+)(?:\s|$)",
    re.IGNORECASE,
)

_ALARM_ROW_RE = re.compile(
    r"^\d+/(Independent|RootCause|nonRootCause)/",
    re.IGNORECASE,
)

_TZ_LINE_RE = re.compile(
    r"Time\s*Zone[^:]*:\s*(\S+)",
    re.IGNORECASE,
)


def parse_huawei_standard(
    raw_outputs: dict[str, str],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Parse standard-profile raw outputs into stack / environment / alarms / clock.

    Missing or unparseable fields become null / [] / 0; never raises on mismatch.
    Empty ``alarm_active`` is success with ``active_count=0``.
    ``now`` overrides the 24h filter reference (tests); otherwise device clock,
    then local time.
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
        ref = ref.replace(tzinfo=timezone.utc)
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
    css_text = _text(outputs, "css_status")
    stack_text = _text(outputs, "stack")
    css_members = _parse_css_members(css_text)
    stack_members = _parse_istack_members(stack_text)
    css_on = bool(re.search(r"CSS\s+Enable\s+switch\s+On", css_text, re.I))

    if css_members or css_on:
        return {
            "stack_type": "css",
            "members": css_members,
            "raw_source": "css_status",
        }
    if stack_members:
        return {
            "stack_type": "stack",
            "members": stack_members,
            "raw_source": "stack",
        }
    if css_text.strip() or stack_text.strip():
        return {"stack_type": "none", "members": [], "raw_source": None}
    return {"stack_type": None, "members": [], "raw_source": None}


def _parse_css_members(text: str) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _CSS_MEMBER_RE.match(raw.strip())
        if not m:
            continue
        members.append(
            {
                "chassis_id": int(m.group("id")),
                "role": m.group("role").capitalize(),
                "priority": int(m.group("priority")),
                "css_enable": m.group("enable").capitalize(),
                "css_mode": m.group("mode"),
                "master_force": m.group("force").capitalize(),
            }
        )
    return members


def _parse_istack_members(text: str) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("member"):
            continue
        m = _STACK_MEMBER_RE.match(line)
        if not m:
            continue
        priority = None
        pri_m = re.search(
            r"\b(?:[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4})\s+(\d+)\b",
            line,
            re.I,
        )
        if pri_m:
            priority = int(pri_m.group(1))
        members.append(
            {
                "chassis_id": int(m.group("id")),
                "role": m.group("role").capitalize(),
                "priority": priority,
            }
        )
    return members


def _parse_environment(outputs: dict[str, str]) -> dict[str, Any]:
    power_text = _text(outputs, "power")
    fan_text = _text(outputs, "fan")
    temp_text = _text(outputs, "temperature")
    health_text = _text(outputs, "health")
    temp_source = "temperature"
    if not temp_text.strip():
        temp_text = health_text
        temp_source = "health" if health_text.strip() else None
    return {
        "power": _parse_power(power_text),
        "fans": _parse_fans(fan_text),
        "temperature": _parse_temperature(temp_text, source=temp_source),
    }


def _iter_chassis_lines(text: str):
    chassis: int | None = None
    for raw in text.splitlines():
        header = _CHASSIS_RE.search(raw)
        if header:
            try:
                chassis = int(header.group(1))
            except ValueError:
                chassis = None
        yield chassis, raw.strip()


def _parse_power(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for chassis, line in _iter_chassis_lines(text):
        m = _PWR_RE.match(line)
        if not m:
            continue
        role = None
        role_m = re.search(r"\b([MSA])\s*$", line)
        if role_m:
            role = role_m.group(1)
        items.append(
            {
                "chassis": chassis,
                "id": m.group("id").upper(),
                "online": m.group("online").capitalize(),
                "mode": m.group("mode"),
                "state": m.group("state"),
                "role": role,
            }
        )
    present = sum(1 for i in items if i["online"] == "Present")
    supplying = sum(1 for i in items if i["state"].lower() == "supply")
    return {
        "present": present,
        "supplying": supplying,
        "count": len(items),
        "items": items,
    }


def _parse_fans(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for chassis, line in _iter_chassis_lines(text):
        m = _FAN_RE.match(line)
        slot_m = None if m else _FAN_SLOT_RE.match(line)
        if not m and not slot_m:
            continue
        mode = None
        mode_m = re.search(r"\b(AUTO|MANUAL)\b", line, re.I)
        if mode_m:
            mode = mode_m.group(1).upper()
        if m:
            fan_id = m.group("id").upper()
            online = m.group("online").capitalize()
            speed = m.group("speed")
            fan_chassis = chassis
        else:
            assert slot_m is not None
            fan_id = f"FAN{slot_m.group('fanid')}"
            online = slot_m.group("online").capitalize()
            speed = slot_m.group("speed")
            fan_chassis = int(slot_m.group("slot"))
        items.append(
            {
                "chassis": fan_chassis,
                "id": fan_id,
                "online": online,
                "speed": speed,
                "mode": mode,
            }
        )
    present = sum(1 for i in items if i["online"] == "Present")
    return {
        "present": present,
        "count": len(items),
        "items": items,
    }


def _parse_temperature(text: str, *, source: str | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for chassis, line in _iter_chassis_lines(text):
        if "Current(C)" in line or line.startswith("Slot"):
            continue
        m = _TEMP_RE.match(line)
        if not m:
            continue
        current = int(m.group("current"))
        upper = None
        nums = re.findall(r"-?\d+", line)
        # slot, sensor, current, lower, lower-resume, upper, upper-resume
        if len(nums) >= 6:
            try:
                upper = int(nums[5])
            except ValueError:
                upper = None
        items.append(
            {
                "chassis": chassis,
                "slot": int(m.group("slot")),
                "status": m.group("status"),
                "current_c": current,
                "upper_c": upper,
            }
        )
    currents = [i["current_c"] for i in items if isinstance(i["current_c"], int)]
    abnormal = sum(1 for i in items if str(i["status"]).lower() != "normal")
    return {
        "source": source,
        "count": len(items),
        "abnormal": abnormal,
        "max_c": max(currents) if currents else None,
        "items": items,
    }


def _parse_alarms(outputs: dict[str, str], *, ref: datetime) -> dict[str, Any]:
    active_text = _text(outputs, "alarm_active")
    trap_text = _text(outputs, "trapbuffer")
    log_text = _text(outputs, "logbuffer")
    active_lines = _active_alarm_lines(active_text)
    trap_lines = _buffer_event_lines(trap_text)
    log_lines = _buffer_event_lines(log_text)

    default_tz = ref.tzinfo or timezone.utc
    parsed_any = False
    recent: list[str] = []
    for line in log_lines:
        ts = _parse_log_timestamp(line, default_tz)
        if ts is None:
            continue
        parsed_any = True
        if ts >= ref - timedelta(hours=24):
            recent.append(line)

    if log_lines and not parsed_any:
        time_filter = "none"
        recent_count = 0
        sample: list[str] = []
    else:
        time_filter = "parsed" if parsed_any else "none"
        recent_count = len(recent)
        sample = recent[:_SAMPLE_LIMIT]

    return {
        "active_count": len(active_lines),
        "max_severity": None,
        "active_sample": active_lines,
        "trap_count": len(trap_lines),
        "log_count": len(log_lines),
        "recent_log_count": len(log_lines),
        "recent_log_last_24h_count": recent_count,
        "recent_log_sample": sample,
        "time_filter": time_filter,
    }


def _active_alarm_lines(text: str) -> list[str]:
    if not text or not text.strip():
        return []
    if re.search(r"\bNO\s+alarm\b", text, re.I):
        return []
    structured: list[str] = []
    generic: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or set(line) <= set("-*="):
            continue
        if re.search(
            r"(unrecognized command|incomplete command|wrong parameter)",
            line,
            re.I,
        ):
            continue
        if _ALARM_ROW_RE.match(line):
            structured.append(line)
            continue
        if re.match(r"^[A-J](=/|[A-J/=])", line):
            continue
        generic.append(line)
    return structured if structured else generic


def _buffer_event_lines(text: str) -> list[str]:
    events: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _LOG_TS_RE.search(line):
            events.append(line)
    return events


def _parse_log_timestamp(line: str, default_tz: Any) -> datetime | None:
    m = _LOG_TS_RE.search(line)
    if not m:
        return None
    mon = _MONTHS.get(m.group("mon")[:1].upper() + m.group("mon")[1:].lower())
    if mon is None:
        return None
    tz = _parse_tz(m.group("tz")) or default_tz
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


def _parse_tz(value: str | None) -> timezone | None:
    if not value:
        return None
    m = re.fullmatch(r"([+-])(\d{2}):(\d{2})", value)
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    hours = int(m.group(2))
    mins = int(m.group(3))
    return timezone(sign * timedelta(hours=hours, minutes=mins))


def _parse_clock(outputs: dict[str, str]) -> dict[str, Any]:
    clock_text = _text(outputs, "clock")
    ntp_text = _text(outputs, "ntp")
    ntp_svc_text = _text(outputs, "ntp_service")
    ntp_used = ntp_text.strip() or ntp_svc_text.strip()

    device_time = None
    timezone_name = None
    for raw in clock_text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if device_time is None and _ISO_TS_RE.search(line):
            device_time = line
        tz_m = _TZ_LINE_RE.search(line)
        if tz_m:
            timezone_name = tz_m.group(1)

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


def _datetime_from_device_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    m = _ISO_TS_RE.search(value)
    if not m:
        return None
    tz = _parse_tz(m.group("tz")) or timezone.utc
    try:
        dt = datetime.strptime(
            f"{m.group('date')} {m.group('time')}",
            "%Y-%m-%d %H:%M:%S",
        )
    except ValueError:
        return None
    return dt.replace(tzinfo=tz)
