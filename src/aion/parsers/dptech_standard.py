"""DPtech LSW + ADX parsers for the standard profile (self-written, no ntc)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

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

# | 2026-08-15 00:04:01  | Notifications | SYSM | ...
_LOG_TS_RE = re.compile(
    r"\|?\s*(?P<date>\d{4}-\d{2}-\d{2})\s+(?P<time>\d{2}:\d{2}:\d{2})"
)

# Sun Aug 16 20:52:44 2026 GMT +8:00
_CLOCK_RE = re.compile(
    r"(?P<dow>[A-Za-z]{3})\s+(?P<mon>[A-Za-z]{3})\s+(?P<day>\d{1,2})\s+"
    r"(?P<hh>\d{2}):(?P<mi>\d{2}):(?P<ss>\d{2})\s+(?P<year>\d{4})"
    r"(?:\s+GMT\s*(?P<tzh>[+-]\d{1,2}):(?P<tzm>\d{2}))?"
)

_VSM_ID_RE = re.compile(r"VSM ID is:\s*(\d+)", re.IGNORECASE)
_VSM_MODE_RE = re.compile(r"VSM mode is:\s*(\S+)", re.IGNORECASE)
_SEP_RE = re.compile(r"^[\-+]{8,}\s*$")

_PWR_RE = re.compile(
    r"Frame\[(?P<frame>\d+)\]\s*power\[(?P<id>\d+)\]\s*status:\s*(?P<state>\S+)",
    re.IGNORECASE,
)
_PWR_BOX_RE = re.compile(
    r"Power\[(?P<id>\d+)\]\s*status:\s*(?P<state>\S+)",
    re.IGNORECASE,
)
_FAN_RE = re.compile(
    r"Frame\[(?P<frame>\d+)\]\s*fan\[(?P<id>\d+)\]\s*status:\s*(?P<state>\S+)",
    re.IGNORECASE,
)
_FAN_BOX_RE = re.compile(
    r"Fan\[(?P<id>\d+)\]\s*status:\s*(?P<state>\S+)",
    re.IGNORECASE,
)
_TEMP_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<board>\S+)\s+"
    r"(?P<board_t>-?\d+)\s+(?P<cpu_t>-?\d+)\s+(?P<sw_t>-?\d+)\s*$"
)

# DPtech environment table has no per-sensor Normal/Abnormal column.
# Readings at or above this Celsius value count as abnormal (audit A3).
# Known lab fixtures peak at 54 °C / 41 °C and stay Normal under this rule.
TEMP_ABNORMAL_C = 70

_FAN_GEAR_RE = re.compile(r"Fan gear:\s*(\S+)", re.IGNORECASE)
_FAN_SPEED_RE = re.compile(r"Fan speed\(R/min\):\s*(\S+)", re.IGNORECASE)


def parse_dptech_standard(
    raw_outputs: dict[str, str],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """
    Parse DPtech LSW / ADX standard outputs into stack / environment / alarms / clock.

    Missing or unparseable fields become null / [] / 0; never raises.
    Raw keys ``ha`` / ``ha_config`` → stack_type='hotbackup'.
    Raw key ``stack`` (VSM) → stack_type='vsm'.
    No independent alarm command: active_count=0.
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
        ref = ref.replace(tzinfo=timezone(timedelta(hours=8)))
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
    ha = _text(outputs, "ha")
    ha_cfg = _text(outputs, "ha_config")
    if ha.strip() or ha_cfg.strip():
        return _parse_hotbackup(ha, ha_cfg)
    text = _text(outputs, "stack")
    members = _parse_vsm_members(text)
    if members:
        return {"stack_type": "vsm", "members": members, "raw_source": "stack"}
    if text.strip():
        return {"stack_type": "vsm", "members": [], "raw_source": "stack"}
    return {"stack_type": None, "members": [], "raw_source": None}


def _kv_lines(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in text.splitlines():
        if ":" not in raw:
            continue
        key, _, value = raw.partition(":")
        norm = re.sub(r"\s+", " ", key.strip().lower())
        if not norm:
            continue
        out[norm] = value.strip()
    return out


def _int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    m = re.search(r"-?\d+", value)
    if not m:
        return None
    try:
        return int(m.group(0))
    except ValueError:
        return None


def _parse_hotbackup(ha: str, ha_cfg: str) -> dict[str, Any]:
    state = _kv_lines(ha)
    cfg = _kv_lines(ha_cfg)
    role_raw = (state.get("state") or "").strip()
    role = role_raw.capitalize() if role_raw else None
    priority = _int_or_none(
        state.get("local priority") or cfg.get("init priority")
    )
    mode = (state.get("hotbackup mode") or cfg.get("hotb type") or "").strip() or None
    enabled_raw = (state.get("hotbackup") or cfg.get("hotbackup") or "").strip().lower()
    enabled: bool | None
    if enabled_raw in ("enable", "enabled"):
        enabled = True
    elif enabled_raw in ("disable", "disabled"):
        enabled = False
    else:
        enabled = None
    member: dict[str, Any] = {
        "chassis_id": None,
        "role": role,
        "priority": priority,
        "mode": mode,
        "enabled": enabled,
        "neighbor_priority": _int_or_none(state.get("neighbor priority")),
        "heartbeat_if": cfg.get("heartbeat ifname") or None,
        "sync_port": cfg.get("sync port") or None,
    }
    members = (
        [member]
        if any(
            member[k] is not None
            for k in ("role", "priority", "mode", "enabled")
        )
        else []
    )
    sources: list[str] = []
    if ha.strip():
        sources.append("ha")
    if ha_cfg.strip():
        sources.append("ha_config")
    return {
        "stack_type": "hotbackup",
        "members": members,
        "raw_source": "+".join(sources) if sources else "ha",
    }


def _parse_vsm_members(text: str) -> list[dict[str, Any]]:
    members: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    in_list = False
    for raw in text.splitlines():
        line = raw.strip()
        if _SEP_RE.match(line):
            if current.get("chassis_id") is not None:
                members.append(current)
                current = {}
            in_list = True
            continue
        if not in_list:
            continue
        mid = _VSM_ID_RE.search(line)
        if mid:
            current["chassis_id"] = int(mid.group(1))
        mode = _VSM_MODE_RE.search(line)
        if mode:
            current["role"] = mode.group(1).rstrip(".").capitalize()
            current["priority"] = None
    if current.get("chassis_id") is not None:
        members.append(current)
    return members


def _parse_environment(outputs: dict[str, str]) -> dict[str, Any]:
    env_text = _text(outputs, "environment")
    power_text = _text(outputs, "power") or env_text
    fan_text = _text(outputs, "fan") or env_text
    return {
        "power": _parse_power(power_text),
        "fans": _parse_fans(fan_text),
        "temperature": _parse_temperature(
            env_text, source="environment" if env_text.strip() else None
        ),
    }


def _parse_power(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _PWR_RE.search(raw)
        chassis: int | None
        pwr_id: str | None = None
        state: str | None = None
        if m:
            chassis = int(m.group("frame"))
            pwr_id = m.group("id")
            state = m.group("state").rstrip(".")
        elif "frame[" not in raw.lower():
            box = _PWR_BOX_RE.search(raw)
            if not box:
                continue
            chassis = None
            pwr_id = box.group("id")
            state = box.group("state").rstrip(".")
        else:
            continue
        if pwr_id is None or state is None:
            continue
        online = "Absent" if state.lower() in ("absent", "abnormal") else "Present"
        if state.lower() == "normal":
            online = "Present"
        items.append(
            {
                "chassis": chassis,
                "id": f"PWR{pwr_id}",
                "online": online,
                "mode": None,
                "state": state,
                "role": None,
            }
        )
    present = sum(1 for i in items if str(i["state"]).lower() == "normal")
    return {
        "present": present,
        "supplying": present,
        "count": len(items),
        "items": items,
    }


def _parse_fans(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _FAN_RE.search(raw)
        chassis: int | None
        fan_id: str | None = None
        state: str | None = None
        if m:
            chassis = int(m.group("frame"))
            fan_id = m.group("id")
            state = m.group("state").rstrip(".")
        elif "frame[" not in raw.lower():
            box = _FAN_BOX_RE.search(raw)
            if not box:
                continue
            chassis = None
            fan_id = box.group("id")
            state = box.group("state").rstrip(".")
        else:
            continue
        if fan_id is None or state is None:
            continue
        gear = None
        speed = None
        g = _FAN_GEAR_RE.search(raw)
        if g:
            gear = g.group(1).rstrip(".")
        s = _FAN_SPEED_RE.search(raw)
        if s:
            speed = s.group(1).rstrip(".")
        items.append(
            {
                "chassis": chassis,
                "id": f"FAN{fan_id}",
                "online": "Present" if state.lower() == "normal" else state,
                "speed": speed,
                "mode": gear,
                "state": state,
            }
        )
    present = sum(1 for i in items if str(i["state"]).lower() == "normal")
    return {"present": present, "count": len(items), "items": items}


def _parse_temperature(text: str, *, source: str | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _TEMP_RE.match(raw.strip())
        if not m:
            continue
        slot = int(m.group("slot"))
        for name, val in (
            ("board", int(m.group("board_t"))),
            ("cpu", int(m.group("cpu_t"))),
            ("switch-chip", int(m.group("sw_t"))),
        ):
            abnormal_item = val >= TEMP_ABNORMAL_C
            items.append(
                {
                    "chassis": None,
                    "slot": slot,
                    "sensor": name,
                    "status": "Abnormal" if abnormal_item else "Normal",
                    "current_c": val,
                    "upper_c": None,
                }
            )
    currents = [i["current_c"] for i in items]
    abnormal = sum(1 for i in items if str(i["status"]).lower() != "normal")
    return {
        "source": source,
        "count": len(items),
        "abnormal": abnormal,
        "max_c": max(currents) if currents else None,
        "items": items,
    }


def _parse_alarms(outputs: dict[str, str], *, ref: datetime) -> dict[str, Any]:
    # No independent alarm command; do not invent active rows from syslog.
    log_lines = _buffer_event_lines(_text(outputs, "log"))
    default_tz = ref.tzinfo or timezone(timedelta(hours=8))
    parsed_any = False
    recent: list[str] = []
    for line in log_lines:
        ts = parse_dptech_log_timestamp(line, default_tz)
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
        "active_count": 0,
        "max_severity": None,
        "active_sample": [],
        "trap_count": 0,
        "log_count": len(log_lines),
        "recent_log_count": len(log_lines),
        "recent_log_last_24h_count": recent_count,
        "recent_log_sample": sample,
        "time_filter": time_filter,
    }


def _buffer_event_lines(text: str) -> list[str]:
    events: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if _LOG_TS_RE.search(line):
            events.append(line)
    return events


def parse_dptech_log_timestamp(
    line: str, default_tz: Any = None
) -> datetime | None:
    """Parse DPtech syslog-recent timestamps. Public for unit tests."""
    m = _LOG_TS_RE.search(line)
    if not m:
        return None
    tz = default_tz or timezone(timedelta(hours=8))
    try:
        dt = datetime.strptime(
            f"{m.group('date')} {m.group('time')}",
            "%Y-%m-%d %H:%M:%S",
        )
    except ValueError:
        return None
    return dt.replace(tzinfo=tz)


def parse_dptech_clock_line(text: str) -> datetime | None:
    """Parse DPtech ``show clock``. Public for unit tests."""
    m = _CLOCK_RE.search(text or "")
    if not m:
        return None
    mon = _MONTHS.get(m.group("mon")[:1].upper() + m.group("mon")[1:].lower())
    if mon is None:
        return None
    tzh = m.group("tzh")
    tzm = m.group("tzm")
    if tzh is not None:
        sign = 1 if str(tzh).startswith("+") or not str(tzh).startswith("-") else -1
        hh = abs(int(tzh))
        mm = int(tzm or 0)
        if str(tzh).startswith("-"):
            sign = -1
        tz = timezone(sign * timedelta(hours=hh, minutes=mm))
    else:
        tz = timezone(timedelta(hours=8))
    try:
        return datetime(
            int(m.group("year")),
            mon,
            int(m.group("day")),
            int(m.group("hh")),
            int(m.group("mi")),
            int(m.group("ss")),
            tzinfo=tz,
        )
    except ValueError:
        return None


def _parse_clock(outputs: dict[str, str]) -> dict[str, Any]:
    clock_text = _text(outputs, "clock")
    ntp_text = _text(outputs, "ntp")
    parsed = parse_dptech_clock_line(clock_text)
    device_time = None
    timezone_name = None
    if parsed is not None:
        raw = parsed.strftime("%Y-%m-%d %H:%M:%S%z")
        if len(raw) >= 5 and raw[-5] in "+-":
            device_time = f"{raw[:-2]}:{raw[-2:]}"
        else:
            device_time = raw
        timezone_name = "UTC+08:00" if parsed.utcoffset() else None
        if parsed.tzinfo is not None:
            off = parsed.utcoffset()
            if off is not None:
                hours = int(off.total_seconds() // 3600)
                mins = int((abs(off.total_seconds()) % 3600) // 60)
                timezone_name = f"UTC{hours:+03d}:{mins:02d}"

    synced: bool | None = None
    detail = None
    if ntp_text.strip():
        lower = ntp_text.lower()
        if re.search(r"unsynchron", lower):
            synced = False
        elif re.search(r"\bsynchron", lower):
            synced = True
        status = "synchronized" if synced else ("unsynchronized" if synced is False else None)
        stratum = None
        sm = re.search(r"stratum\s+(\d+)", ntp_text, re.I)
        if sm:
            stratum = sm.group(1)
        ref = None
        rm = re.search(r"reference clock is\s+(\S+)", ntp_text, re.I)
        if rm:
            ref = rm.group(1)
        bits: list[str] = []
        if status:
            bits.append(status)
        if stratum:
            bits.append(f"stratum={stratum}")
        if ref:
            bits.append(f"ref={ref}")
        detail = "; ".join(bits) if bits else ntp_text.strip().splitlines()[0][:200]

    return {
        "device_time": device_time,
        "timezone": timezone_name,
        "ntp_synchronized": synced,
        "ntp_detail": detail,
    }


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
