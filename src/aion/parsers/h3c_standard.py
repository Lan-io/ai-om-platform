"""H3C Comware parsers for the standard profile (self-written, no ntc)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from aion.parsers._common import (
    DEFAULT_TZ,
    alarms_payload,
    env_source,
    filter_recent_lines,
    iso_offset_colon,
    kv_line as _kv_line,
    matching_lines,
    month_number,
    output_text as _text,
    resolve_reference,
    section_inputs,
)

_ENV_INPUTS = {
    "power": ("power", "power_supply"),
    # ``display environment`` is the temperature table. Unlike DPtech, this
    # parser does not read it when ``fan`` is empty, so it is not a fan input.
    "fans": ("fan",),
    "temperature": ("environment",),
}
_ALARM_INPUTS = {"alarms": ("alarm",), "logs": ("logbuffer",)}
_CLOCK_INPUTS = {"ntp": ("ntp", "ntp_service")}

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

_TZ_OFFSET_RE = re.compile(
    r"Time\s*Zone\s*:\s*(\S+)\s+(add|minus)\s+(\d{2}):(\d{2}):(\d{2})",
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

# S5120-EI / S5130S multi-line form:
#   " Slot 1 " / "      FAN    1 " / "      State    : Fault "
_SLOT_HDR_RE = re.compile(r"^Slot\s+(?P<slot>\d+)\s*:?$", re.IGNORECASE)
_UNIT_HDR_RE = re.compile(
    r"^(?P<kind>FAN|Power)\s+(?P<id>\d+)\s*:?$", re.IGNORECASE
)
_STATE_KV_RE = re.compile(r"^State\s*:\s*(?P<state>\S+)", re.IGNORECASE)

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
    ref = resolve_reference(
        now,
        clock.get("device_time"),
        naive_tz=_tz_from_clock(clock) or DEFAULT_TZ,
    )
    alarms = _parse_alarms(outputs, ref=ref)
    return {
        "stack": stack,
        "environment": environment,
        "alarms": alarms,
        "clock": clock,
    }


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
    power_text = _text(outputs, "power")
    power_name = "power"
    if not power_text.strip():
        power_text = _text(outputs, "power_supply")
        power_name = "power_supply"
    fan_text = _text(outputs, "fan")
    env_text = _text(outputs, "environment")
    power = _parse_power(power_text)
    power["source"] = env_source(power_text, power_name, kind="power")
    fans = _parse_fans(fan_text)
    fans["source"] = env_source(fan_text, "fan", kind="fan")
    return {
        "power": power,
        "fans": fans,
        "temperature": _parse_temperature(
            env_text,
            source=env_source(env_text, "environment", kind="temperature"),
        ),
        "inputs": section_inputs(_ENV_INPUTS),
    }


def _iter_multiline_units(text: str, kind: str):
    """Yield ``(slot, unit_id, state)`` from the S5120-EI style layout.

    ``Slot n`` header → current chassis; ``FAN n`` / ``Power n`` header of
    the matching kind → pending unit; ``State : X`` → emit and clear. A new
    slot or unit header clears a pending unit without a state.
    """
    slot: int | None = None
    pending: int | None = None
    for raw in text.splitlines():
        line = raw.strip()
        slot_m = _SLOT_HDR_RE.match(line)
        if slot_m:
            slot = int(slot_m.group("slot"))
            pending = None
            continue
        unit_m = _UNIT_HDR_RE.match(line)
        if unit_m:
            pending = (
                int(unit_m.group("id"))
                if unit_m.group("kind").lower() == kind
                else None
            )
            continue
        if pending is None:
            continue
        state_m = _STATE_KV_RE.match(line)
        if state_m:
            yield slot, pending, state_m.group("state")
            pending = None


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
    if not items:
        for slot, unit_id, state in _iter_multiline_units(text, "power"):
            items.append(
                {
                    "chassis": slot,
                    "id": f"PWR{unit_id}",
                    "online": "Absent" if state.lower() == "absent" else "Present",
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
    if not items:
        for slot, unit_id, state in _iter_multiline_units(text, "fan"):
            items.append(
                {
                    "chassis": slot,
                    "id": f"FAN{unit_id}",
                    "online": "Absent" if state.lower() == "absent" else "Present",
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
    trap_lines = matching_lines(_text(outputs, "trapbuffer"), _H3C_LOG_TS_RE)
    log_lines = matching_lines(_text(outputs, "logbuffer"), _H3C_LOG_TS_RE)
    default_tz = ref.tzinfo or DEFAULT_TZ

    def _ts(line: str) -> datetime | None:
        return parse_h3c_log_timestamp(line, default_tz)

    recent = filter_recent_lines(log_lines, _ts, ref)
    recent_count = recent.count
    sample = recent.sample
    events = recent.events
    parsed_any = recent.parsed_any or any(_ts(line) is not None for line in trap_lines)
    if log_lines and not recent.parsed_any:
        time_filter = "none"
        recent_count = 0
        sample = []
        events = []
    else:
        time_filter = "parsed" if parsed_any else "none"
    return alarms_payload(
        active_lines=active_lines,
        trap_count=len(trap_lines),
        log_lines=log_lines,
        time_filter=time_filter,
        recent_count=recent_count,
        sample=sample,
        max_severity=_max_severity(active_lines),
        events=events,
        inputs=_ALARM_INPUTS,
    )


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


def parse_h3c_log_timestamp(line: str, default_tz: Any = None) -> datetime | None:
    """Parse H3C log/trap timestamps. Public for unit tests."""
    m = _H3C_LOG_TS_RE.search(line)
    if not m:
        return None
    mon = month_number(m.group("mon"))
    if mon is None:
        return None
    tz = default_tz or DEFAULT_TZ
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
    tz = DEFAULT_TZ
    m_tz = _TZ_OFFSET_RE.search(text)
    if m_tz:
        sign = 1 if m_tz.group(2).lower() == "add" else -1
        tz = timezone(
            timedelta(hours=sign * int(m_tz.group(3)), minutes=sign * int(m_tz.group(4)))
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
        device_time = iso_offset_colon(parsed)
    m_tz = _TZ_OFFSET_RE.search(clock_text)
    if m_tz:
        op = "+" if m_tz.group(2).lower() == "add" else "-"
        timezone_name = f"{m_tz.group(1)}{op}{m_tz.group(3)}:{m_tz.group(4)}"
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
        "inputs": section_inputs(_CLOCK_INPUTS),
    }


def _tz_from_clock(clock: dict[str, Any]) -> timezone | None:
    name = clock.get("timezone")
    if not isinstance(name, str):
        return None
    m = re.search(r"\+(\d{2}):(\d{2})", name)
    if not m:
        return None
    return timezone(timedelta(hours=int(m.group(1)), minutes=int(m.group(2))))
