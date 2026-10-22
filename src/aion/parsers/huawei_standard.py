"""Huawei VRP parsers for the standard profile (self-written, no ntc)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from aion.parsers._common import (
    DEFAULT_TZ,
    alarms_payload,
    env_source,
    filter_recent_lines,
    kv_line as _kv_line,
    matching_lines,
    month_number,
    output_text as _text,
    parse_tz_offset,
    resolve_reference,
    section_inputs,
)

_ENV_INPUTS = {
    "power": ("power",),
    "fans": ("fan",),
    "temperature": ("temperature", "health"),
}
# trapbuffer is its own read (trap_count). It is not a logbuffer fallback:
# a successful alarm_active or logbuffer must not hide a failed trapbuffer.
_ALARM_INPUTS = {
    "alarms": ("alarm_active",),
    "traps": ("trapbuffer",),
    "logs": ("logbuffer",),
}
_CLOCK_INPUTS = {"ntp": ("ntp", "ntp_service")}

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

# "No Present mode State Num": 16 Yes DC Normal Abnormal(0)/Normal(2)
# The last column is kept verbatim. It is not a fault/normal judgement.
_USG_PWR_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<online>Yes|No)\s+(?P<mode>\S+)\s+"
    r"(?P<state>\S+)\s+(?P<composite>\S+)\s*$",
    re.IGNORECASE,
)

# PowerNo may be PWRI rather than PWR<digits>.
_AC_PWR_RE = re.compile(
    r"^(?P<id>PWR[A-Za-z0-9]+)\s+"
    r"(?P<online>Yes|No|Present|Absent)\s+"
    r"(?P<mode>\S+)\s+(?P<state>\S+)\b",
    re.IGNORECASE,
)

_FAN_RE = re.compile(
    r"^(?P<id>FAN\d+)\s+\S+\s+(?P<online>Present|Absent)\s+"
    r"(?P<register>\S+)\s+(?P<speed>\d+%)",
    re.IGNORECASE,
)

_FAN_SLOTID_RE = re.compile(r"^Slotid\s*:\s*(?P<slot>\d+)\s*$", re.IGNORECASE)
_FAN_PRESENT_RE = re.compile(r"^Present\s*:\s*(?P<value>\S+)\s*$", re.IGNORECASE)
_FAN_BLOCK_STATUS_RE = re.compile(r"^Status\s*:\s*(?P<value>\S+)\s*$", re.IGNORECASE)
_FAN_SPEED_RE = re.compile(r"^\[(?P<fanid>\d+)\]\s*(?P<speed>\d+)\s*%\s*$")
_FAN_SENTENCE_RE = re.compile(
    r"^Slot\s+(?P<slot>\d+)\s*:\s*Fan\s+(?P<fanid>\d+)\s+is\s+"
    r"(?P<status>[A-Za-z]+)\.?\s*$",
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

# Slot Card SensorNo SensorName Status Upper Lower Temperature.(C)
# Name is one or more tokens, so the status word is not read as the sensor.
_AC_TEMP_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<card>\S+)\s+(?P<sensor_no>\d+)\s+"
    r"(?P<name>.+?)\s+"
    r"(?P<status>Normal|Abnormal|Minor|Major|Fatal)\s+"
    r"(?P<upper>-?\d+)\s+(?P<lower>-?\d+)\s+(?P<current>-?\d+)\s*$",
    re.IGNORECASE,
)
# USG9560 ``display temperature`` (no ``all``). PCB starts with a letter, so
# slot-leading S-series and AC rows do not match. Six integers follow the
# status word: Minor, Major, Fatal, Adj_speed, an unlabeled mid value, Temp.
# current_c is Temp. upper_c stores Fatal only. The mid value is not a limit.
_USG_SLOT_RE = re.compile(r"^SlotID\s*(?P<slot>\d+)\s*:?\s*$", re.IGNORECASE)
_USG_TEMP_RE = re.compile(
    r"^(?P<pcb>[A-Za-z][A-Za-z0-9]*)\s+"
    r"(?P<i2c>\d+)\s+(?P<addr>\d+)\s+(?P<chl>\d+)\s+"
    r"(?P<status>Normal|Abnormal|Minor|Major|Fatal)\s+"
    r"(?P<minor>\d+)\s+(?P<major>\d+)\s+(?P<fatal>\d+)\s+"
    r"\d+\s+\d+\s+(?P<current>-?\d+)\s*$",
    re.IGNORECASE,
)

_ALARM_ROW_RE = re.compile(
    r"^\d+/(Independent|RootCause|nonRootCause)/",
    re.IGNORECASE,
)
# Column G on a structured active-alarm row (after the alarm name).
_ALARM_LEVELS = ("CRITICAL", "MAJOR", "MINOR", "WARNING", "INFO")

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
    ref = resolve_reference(now, clock.get("device_time"))
    alarms = _parse_alarms(outputs, ref=ref)
    return {
        "stack": stack,
        "environment": environment,
        "alarms": alarms,
        "clock": clock,
    }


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
    chosen_text, temp_source, temp_inputs = _select_temperature(temp_text, health_text)
    power = _parse_power(power_text)
    power["source"] = env_source(power_text, "power", kind="power")
    fans = _parse_fans(fan_text)
    fans["source"] = env_source(fan_text, "fan", kind="fan")
    env_inputs = dict(_ENV_INPUTS)
    env_inputs["temperature"] = temp_inputs
    return {
        "power": power,
        "fans": fans,
        "temperature": _parse_temperature(
            chosen_text,
            source=env_source(chosen_text, temp_source, kind="temperature"),
        ),
        "inputs": section_inputs(env_inputs),
    }


def _select_temperature(temp_text: str, health_text: str) -> tuple[str, str, tuple[str, ...]]:
    """Return the temperature text, its source name, and the inputs to declare.

    ``health`` is a fallback only when ``temperature`` is blank and ``health``
    itself contains temperature rows. A CPU/memory table is not a temperature
    source and is not listed in ``inputs``, so its success cannot hide a
    failed ``temperature`` command.
    """
    chain = _ENV_INPUTS["temperature"]
    if temp_text.strip():
        return temp_text, "temperature", chain
    if _parse_temperature(health_text, source=None)["count"] > 0:
        return health_text, "health", chain
    if health_text.strip():
        return "", "temperature", ("temperature",)
    return health_text, "health", chain


def _online_present(online: str) -> bool:
    return online.lower() in {"present", "yes"}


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
        if m:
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
            continue
        usg = _USG_PWR_RE.match(line)
        if usg:
            items.append(
                {
                    "chassis": chassis,
                    "id": usg.group("id"),
                    "online": usg.group("online").capitalize(),
                    "mode": usg.group("mode"),
                    "state": usg.group("state"),
                    "role": None,
                    "composite": usg.group("composite"),
                }
            )
            continue
        ac = _AC_PWR_RE.match(line)
        if not ac:
            continue
        items.append(
            {
                "chassis": chassis,
                "id": ac.group("id").upper(),
                "online": ac.group("online").capitalize(),
                "mode": ac.group("mode"),
                "state": ac.group("state"),
                "role": None,
            }
        )
    present = sum(1 for i in items if _online_present(str(i["online"])))
    supplying = sum(1 for i in items if i["state"].lower() == "supply")
    return {
        "present": present,
        "supplying": supplying,
        "count": len(items),
        "items": items,
    }


def _parse_fans(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    block_slot: int | None = None
    block_online: str | None = None
    block_mode: str | None = None
    for chassis, line in _iter_chassis_lines(text):
        slotid = _FAN_SLOTID_RE.match(line)
        if slotid:
            block_slot = int(slotid.group("slot"))
            block_online = None
            block_mode = None
            continue
        if block_slot is not None:
            present = _FAN_PRESENT_RE.match(line)
            if present:
                block_online = present.group("value").capitalize()
                continue
            block_status = _FAN_BLOCK_STATUS_RE.match(line)
            if block_status:
                block_mode = block_status.group("value").upper()
                continue
            speed = _FAN_SPEED_RE.match(line)
            if speed:
                items.append(
                    {
                        "chassis": block_slot,
                        "id": speed.group("fanid"),
                        "online": block_online or "",
                        "speed": f"{speed.group('speed')}%",
                        "mode": block_mode,
                        "state": None,
                    }
                )
                continue
        sentence = _FAN_SENTENCE_RE.match(line)
        if sentence:
            status_word = sentence.group("status").capitalize()
            absent = status_word.lower() == "absent"
            items.append(
                {
                    "chassis": int(sentence.group("slot")),
                    "id": f"FAN{sentence.group('fanid')}",
                    "online": "Absent" if absent else "Present",
                    "speed": None,
                    "mode": None,
                    "state": status_word,
                }
            )
            continue
        m = _FAN_RE.match(line)
        slot_m = None if m else _FAN_SLOT_RE.match(line)
        if not m and not slot_m:
            continue
        mode = None
        mode_m = re.search(r"\b(AUTO|MANUAL)\b", line, re.I)
        if mode_m:
            mode = mode_m.group(1).upper()
        state: str | None = None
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
            state = slot_m.group("status")
        items.append(
            {
                "chassis": fan_chassis,
                "id": fan_id,
                "online": online,
                "speed": speed,
                "mode": mode,
                "state": state,
            }
        )
    present = sum(1 for i in items if _online_present(str(i["online"])))
    return {
        "present": present,
        "count": len(items),
        "items": items,
    }


def _usg_temperature_item(line: str, slot: int | None, chassis: int | None) -> dict[str, Any] | None:
    """One USG sensor row, or None when the line is a header or another layout."""
    m = _USG_TEMP_RE.match(line)
    if not m:
        return None
    return {
        "chassis": chassis,
        "slot": slot,
        "sensor": f"{m.group('pcb')}:{m.group('i2c')}/{m.group('addr')}/{m.group('chl')}",
        "status": m.group("status"),
        "current_c": int(m.group("current")),
        "upper_c": int(m.group("fatal")),
    }


def _temperature_item(chassis: int | None, line: str) -> dict[str, Any] | None:
    ac = _AC_TEMP_RE.match(line)
    if ac:
        name = ac.group("name").strip()
        category = name.split()[-1] if name else ""
        return {
            "chassis": chassis,
            "slot": int(ac.group("slot")),
            "sensor": category,
            "status": ac.group("status"),
            "current_c": int(ac.group("current")),
            "lower_c": int(ac.group("lower")),
            "upper_c": int(ac.group("upper")),
        }
    m = _TEMP_RE.match(line)
    if not m:
        return None
    current = int(m.group("current"))
    upper = None
    # Columns after Current(C): lower, lower-resume, upper, upper-resume.
    # Count from the match end: Sensor may be NA (S5720), so a fixed
    # index over the whole line would land on upper-resume.
    tail = re.findall(r"-?\d+", line[m.end("current") :])
    if len(tail) >= 3:
        upper = int(tail[2])
    return {
        "chassis": chassis,
        "slot": int(m.group("slot")),
        "status": m.group("status"),
        "current_c": current,
        "upper_c": upper,
    }


def _parse_temperature(text: str, *, source: str | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    slot_id: int | None = None
    for chassis, line in _iter_chassis_lines(text):
        slot_header = _USG_SLOT_RE.match(line)
        if slot_header:
            slot_id = int(slot_header.group("slot"))
            continue
        usg = _usg_temperature_item(line, slot_id, chassis)
        if usg is not None:
            items.append(usg)
            continue
        if "Current(C)" in line or "Temperature.(C)" in line or line.startswith("Slot"):
            continue
        item = _temperature_item(chassis, line)
        if item is None:
            continue
        items.append(item)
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
    active_lines = _active_alarm_lines(_text(outputs, "alarm_active"))
    trap_lines = matching_lines(_text(outputs, "trapbuffer"), _LOG_TS_RE)
    log_lines = matching_lines(_text(outputs, "logbuffer"), _LOG_TS_RE)
    default_tz = ref.tzinfo or DEFAULT_TZ
    recent = filter_recent_lines(
        log_lines,
        lambda line: _parse_log_timestamp(line, default_tz),
        ref,
    )
    return alarms_payload(
        active_lines=active_lines,
        trap_count=len(trap_lines),
        log_lines=log_lines,
        time_filter=recent.time_filter,
        recent_count=recent.count,
        sample=recent.sample,
        max_severity=_max_alarm_severity(active_lines),
        events=recent.events,
        inputs=_ALARM_INPUTS,
    )


def _alarm_level(line: str) -> str | None:
    """Level token on a structured ``display alarm active`` row, if present."""
    if not _ALARM_ROW_RE.match(line):
        return None
    parts = line.split("/")
    if len(parts) < 7:
        return None
    level = parts[6].strip().upper()
    if level in _ALARM_LEVELS:
        return level
    return None


def _max_alarm_severity(lines: list[str]) -> str | None:
    found = {level for line in lines if (level := _alarm_level(line))}
    for level in _ALARM_LEVELS:
        if level in found:
            return level
    return None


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


def _parse_log_timestamp(line: str, default_tz: Any) -> datetime | None:
    m = _LOG_TS_RE.search(line)
    if not m:
        return None
    mon = month_number(m.group("mon"))
    if mon is None:
        return None
    tz = parse_tz_offset(m.group("tz")) or default_tz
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
        "inputs": section_inputs(_CLOCK_INPUTS),
    }
