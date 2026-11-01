"""H3C Comware parsers for the standard profile (self-written, no ntc)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from aion.cli_reject import cli_rejected_message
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
# Generic active-alarm candidate. The H3C plugin passes series-edited names
# into ``parse_h3c_standard``. This module does not import profiles. No
# current-alarm fallback is registered: Release 2202 / 1513 / 6113 reject
# ``display alarm``, and trapbuffer is a historical trap buffer, not a
# current-alarm table. Those releases are registered as confirmed
# unsupported (LAN-157). That only changes the report hint, not this chain.
H3C_ALARM_CANDIDATES = ("alarm",)


def h3c_plumbed_inputs() -> dict[str, tuple[str, ...]]:
    """Sections that read a caller-supplied candidate chain.

    This map is the only rename allow-list. ``parse_h3c_standard`` reads
    ``alarms`` and no other section. The H3C plugin forwards the map, and
    command selection asks the plugin before it applies a rename.
    """
    return {"alarms": H3C_ALARM_CANDIDATES}


def h3c_supplied_alarm_names(
    chains: Mapping[str, Sequence[str]],
) -> tuple[str, ...]:
    """Alarm names from ``chains``, or the generic chain when alarms are absent.

    Any key other than ``alarms`` is a registration error. Command selection
    calls this before a rename, so an unsupported section does not replace
    a collected command.
    """
    extra = sorted(key for key in chains if key != "alarms")
    if extra:
        raise ValueError(
            "H3C standard parser does not accept renamed candidates for "
            + ", ".join(extra)
        )
    supplied = chains.get("alarms")
    if supplied is None:
        return H3C_ALARM_CANDIDATES
    return tuple(supplied)


# Logs only. The generic alarm chain is ``H3C_ALARM_CANDIDATES``, or the
# tuple the plugin passes in. This mapping does not repeat that chain.
_ALARM_INPUTS = {"logs": ("logbuffer",)}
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

# S9810: "Chassis 1:" / "PowerID State Current..." / "1 Normal 3.79 ..."
# S5130S adds a Mode column: "1 Normal AC -- -- --"
_CHASSIS_HDR_RE = re.compile(r"^Chassis\s+(?P<id>\d+)\s*:?\s*$", re.IGNORECASE)
_POWERID_HDR_RE = re.compile(r"^PowerID\s+State\b", re.IGNORECASE)
_POWER_ROW_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<state>[A-Za-z][A-Za-z-]*)\b",
)
_POWER_ROW_MODE_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<state>[A-Za-z][A-Za-z-]*)\s+(?P<mode>\S+)",
)

# S9810 fans: "Fan-tray 1:" / "Status : Normal" / "1 Normal 7828"
_FAN_TRAY_RE = re.compile(r"^Fan-tray\s+(?P<id>\d+)\s*:?\s*$", re.IGNORECASE)
_STATUS_KV_RE = re.compile(r"^Status\s*:\s*(?P<state>\S+)", re.IGNORECASE)
_FAN_SPEED_HDR_RE = re.compile(r"^Fan\s+Status\s+Speed\b", re.IGNORECASE)
_FAN_SPEED_ROW_RE = re.compile(
    r"^(?P<id>\d+)\s+(?P<state>[A-Za-z][A-Za-z-]*)\s+(?P<speed>\d+)\s*$",
)

# 0     hotspot 1 35 0      80       97     NA
_TEMP_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<sensor>hotspot|inflow|outflow)\s+"
    r"(?P<sid>\d+)\s+(?P<temp>-?\d+)\s+(?P<lower>-?\d+)\s+"
    r"(?P<warning>-?\d+)\s+(?P<alarm>-?\d+)",
    re.IGNORECASE,
)
# S9810: chassis, then slot, then the same sensor columns.
_TEMP_CHASSIS_RE = re.compile(
    r"^(?P<chassis>\d+)\s+(?P<slot>\d+)\s+"
    r"(?P<sensor>hotspot|inflow|outflow)\s+"
    r"(?P<sid>\d+)\s+(?P<temp>-?\d+)\s+(?P<lower>-?\d+)\s+"
    r"(?P<warning>-?\d+)\s+(?P<alarm>-?\d+)",
    re.IGNORECASE,
)
# S5120-SI: slot is a preceding "Slot N" header, not a column.
_TEMP_SENSOR_RE = re.compile(
    r"^(?P<sensor>hotspot|inflow|outflow)\s+"
    r"(?P<sid>\d+)\s+(?P<temp>-?\d+|NA)\s+"
    r"(?P<lower>-?\d+|NA)\s+(?P<warning>-?\d+|NA)\s+"
    r"(?P<alarm>-?\d+|NA)\b",
    re.IGNORECASE,
)
_TEMP_SLOTNO_HDR_RE = re.compile(
    r"^SlotNo\b.*\bTemperature\b.*\bLower\b.*\bUpper\b",
    re.IGNORECASE,
)
# S5120-EI: "1 37 0 55" under that header. No warning/alarm columns.
_TEMP_FOUR_RE = re.compile(
    r"^(?P<slot>\d+)\s+(?P<temp>-?\d+)\s+(?P<lower>-?\d+)\s+(?P<upper>-?\d+)\s*$"
)
# Alarm/Warning feed temperature.abnormal (existing P2). AboveUpper does not.
_SCORED_TEMP_STATUS = frozenset({"Alarm", "Warning"})

# A current-alarm table header. Columns are read from the header itself:
# ``Slot Level Info``, ``Slot CPU Level Info`` and the multi-chassis
# ``Chassis Slot CPU Level Info`` each place the level word differently.
# ``\b`` also matches ``Info:`` / ``Info.``. Those are not headers; the token
# check below rejects them instead of raising.
_ALARM_TABLE_HEADER_RE = re.compile(
    r"^(?:Chassis\s+)?Slot\s+(?:CPU\s+)?Level\s+Info\b",
    re.IGNORECASE,
)
_NO_ALARM_RE = re.compile(r"\bNO\s+alarm\b", re.IGNORECASE)
_ALARM_LEVELS = ("EMERGENCY", "ALERT", "CRITICAL", "ERROR", "WARNING", "NOTICE", "INFO")
# Chassis id is digits. Slot and CPU are digits or ``-`` (system-wide rows).
_ALARM_CHASSIS_RE = re.compile(r"^\d+$")
_ALARM_INDEX_RE = re.compile(r"^(?:\d+|-)$")


def parse_h3c_standard(
    raw_outputs: dict[str, str],
    *,
    now: datetime | None = None,
    alarm_names: Sequence[str] | None = None,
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
    alarms = _parse_alarms(outputs, ref=ref, alarm_names=alarm_names)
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


def _online_for(state: str) -> str:
    return "Absent" if state.lower() == "absent" else "Present"


def _power_item(
    chassis: int | None,
    unit_id: object,
    state: str,
    mode: str | None = None,
) -> dict[str, Any]:
    return {
        "chassis": chassis,
        "id": f"PWR{unit_id}",
        "online": _online_for(state),
        "mode": mode,
        "state": state,
        "role": None,
    }


def _fan_item(
    chassis: int | None,
    unit_id: str,
    state: str,
    speed: str | None = None,
) -> dict[str, Any]:
    return {
        "chassis": chassis,
        "id": unit_id,
        "online": _online_for(state),
        "speed": speed,
        "mode": None,
        "state": state,
    }


def _header_chassis(line: str) -> int | None:
    """Chassis id from ``Chassis N`` or ``Slot N``. None when the line is neither."""
    chassis_m = _CHASSIS_HDR_RE.match(line)
    if chassis_m:
        return int(chassis_m.group("id"))
    slot_m = _SLOT_HDR_RE.match(line)
    if slot_m:
        return int(slot_m.group("slot"))
    return None


def _parse_powerid_table(text: str) -> list[dict[str, Any]]:
    """PowerID rows. Mode is read only when the header has that column."""
    chassis: int | None = None
    in_table = False
    has_mode = False
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        header_chassis = _header_chassis(line)
        if header_chassis is not None:
            chassis = header_chassis
            in_table = False
            continue
        if _POWERID_HDR_RE.match(line):
            in_table = True
            has_mode = re.search(r"\bMode\b", line, re.IGNORECASE) is not None
            continue
        if not in_table:
            continue
        if has_mode:
            row = _POWER_ROW_MODE_RE.match(line)
            if not row:
                continue
            items.append(
                _power_item(chassis, row.group("id"), row.group("state"), row.group("mode"))
            )
            continue
        row = _POWER_ROW_RE.match(line)
        if not row:
            continue
        items.append(_power_item(chassis, row.group("id"), row.group("state")))
    return items


def _parse_fan_trays(text: str) -> list[dict[str, Any]]:
    """Fan-tray status plus the speed rows under ``Fan Status Speed``.

    Blank lines between ``Fan-tray N:`` and ``Status :`` stay inside the tray.
    A tray without a Status line is not invented as Normal.
    """
    chassis: int | None = None
    pending_tray: int | None = None
    in_speed = False
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        header_chassis = _header_chassis(line)
        if header_chassis is not None:
            chassis = header_chassis
            pending_tray = None
            in_speed = False
            continue
        tray_m = _FAN_TRAY_RE.match(line)
        if tray_m:
            pending_tray = int(tray_m.group("id"))
            in_speed = False
            continue
        if pending_tray is not None:
            status_m = _STATUS_KV_RE.match(line)
            if status_m:
                items.append(
                    _fan_item(chassis, f"TRAY{pending_tray}", status_m.group("state"))
                )
                pending_tray = None
                continue
        if _FAN_SPEED_HDR_RE.match(line):
            in_speed = True
            continue
        if not in_speed:
            continue
        speed_m = _FAN_SPEED_ROW_RE.match(line)
        if not speed_m:
            continue
        items.append(
            _fan_item(
                chassis,
                f"FAN{speed_m.group('id')}",
                speed_m.group("state"),
                speed_m.group("speed"),
            )
        )
    return items


def _parse_power(text: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for raw in text.splitlines():
        m = _PWR_RE.match(raw.strip())
        if not m:
            continue
        items.append(_power_item(None, m.group("id"), m.group("state")))
    if not items:
        for slot, unit_id, state in _iter_multiline_units(text, "power"):
            items.append(_power_item(slot, unit_id, state))
    if not items:
        items.extend(_parse_powerid_table(text))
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
        items.append(_fan_item(None, f"FAN{m.group('id')}", m.group("state")))
    if not items:
        for slot, unit_id, state in _iter_multiline_units(text, "fan"):
            items.append(_fan_item(slot, f"FAN{unit_id}", state))
    if not items:
        items.extend(_parse_fan_trays(text))
    present = sum(1 for i in items if i["online"] == "Present")
    return {"present": present, "count": len(items), "items": items}


def _opt_int(token: str) -> int | None:
    if token.lower() == "na":
        return None
    return int(token)


def _limit_status(current: int, warning: int | None, alarm: int | None) -> str:
    if alarm is not None and current >= alarm:
        return "Alarm"
    if warning is not None and current >= warning:
        return "Warning"
    return "Normal"


def _temp_item(
    *,
    chassis: int | None,
    slot: int | None,
    sensor: str | None,
    status: str,
    current: int,
    lower: int | None,
    upper: int | None,
) -> dict[str, Any]:
    return {
        "chassis": chassis,
        "slot": slot,
        "sensor": sensor,
        "status": status,
        "current_c": current,
        "lower_c": lower,
        "upper_c": upper,
    }


def _temp_from_limits(
    match: re.Match[str],
    *,
    chassis: int | None,
    slot: int,
) -> dict[str, Any]:
    current = int(match.group("temp"))
    warning = int(match.group("warning"))
    alarm = int(match.group("alarm"))
    return _temp_item(
        chassis=chassis,
        slot=slot,
        sensor=f"{match.group('sensor')} {match.group('sid')}",
        status=_limit_status(current, warning, alarm),
        current=current,
        lower=int(match.group("lower")),
        upper=warning,
    )


def _parse_temperature(text: str, *, source: str | None) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    slot_header: int | None = None
    slotno_table = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        slot_m = _SLOT_HDR_RE.match(line)
        if slot_m:
            slot_header = int(slot_m.group("slot"))
            continue
        if _TEMP_SLOTNO_HDR_RE.match(line):
            slotno_table = True
            continue
        chassis_m = _TEMP_CHASSIS_RE.match(line)
        if chassis_m:
            items.append(
                _temp_from_limits(
                    chassis_m,
                    chassis=int(chassis_m.group("chassis")),
                    slot=int(chassis_m.group("slot")),
                )
            )
            continue
        classic = _TEMP_RE.match(line)
        if classic:
            items.append(
                _temp_from_limits(classic, chassis=None, slot=int(classic.group("slot")))
            )
            continue
        sensor_m = _TEMP_SENSOR_RE.match(line)
        if sensor_m:
            current = _opt_int(sensor_m.group("temp"))
            if current is None:
                continue
            warning = _opt_int(sensor_m.group("warning"))
            alarm = _opt_int(sensor_m.group("alarm"))
            items.append(
                _temp_item(
                    chassis=None,
                    slot=slot_header,
                    sensor=f"{sensor_m.group('sensor')} {sensor_m.group('sid')}",
                    status=_limit_status(current, warning, alarm),
                    current=current,
                    lower=_opt_int(sensor_m.group("lower")),
                    upper=warning,
                )
            )
            continue
        if not slotno_table:
            continue
        four = _TEMP_FOUR_RE.match(line)
        if not four:
            continue
        current = int(four.group("temp"))
        upper = int(four.group("upper"))
        # Strictly over the device upper limit. Equal stays Normal.
        # AboveUpper is not Alarm/Warning, so abnormal stays 0 until
        # docs/reporting.md defines a deduction for this table.
        status = "AboveUpper" if current > upper else "Normal"
        items.append(
            _temp_item(
                chassis=None,
                slot=int(four.group("slot")),
                sensor=None,
                status=status,
                current=current,
                lower=int(four.group("lower")),
                upper=upper,
            )
        )
    currents = [i["current_c"] for i in items]
    abnormal = sum(1 for i in items if i["status"] in _SCORED_TEMP_STATUS)
    return {
        "source": source,
        "count": len(items),
        "abnormal": abnormal,
        "max_c": max(currents) if currents else None,
        "items": items,
    }


def _parse_alarms(
    outputs: dict[str, str],
    *,
    ref: datetime,
    alarm_names: Sequence[str] | None = None,
) -> dict[str, Any]:
    # ``None`` is the generic chain. An explicit tuple, including empty, is
    # the chain the caller already selected.
    names = H3C_ALARM_CANDIDATES if alarm_names is None else tuple(alarm_names)
    # The single production ``alarm`` command goes through the same validation
    # as a chain, so non-table text cannot read as zero alarms.
    table, alarm_names, foreign, outcome = _select_alarm_chain(outputs, names)
    active_lines = list(table.rows)
    alarm_inputs: Mapping[str, Sequence[str]] = {
        "alarms": alarm_names,
        "logs": _ALARM_INPUTS["logs"],
    }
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
    payload = alarms_payload(
        active_lines=active_lines,
        trap_count=len(trap_lines),
        log_lines=log_lines,
        time_filter=time_filter,
        recent_count=recent_count,
        sample=sample,
        max_severity=_max_severity(table.levels),
        events=events,
        inputs=alarm_inputs,
    )
    # ``rows`` / ``empty`` are a real table, including an explicit no-alarm
    # line and a header with no data rows. ``unevaluated`` is blank, rejected,
    # or non-table text. load_day uses this field so a trailing blank success
    # is not a valid zero. Huawei and DPtech do not set it and keep the
    # older blank-success rule.
    payload["alarm_outcome"] = outcome
    if foreign:
        # Not an ``inputs`` source and not a valid zero. load_day folds these
        # names into the same ``command_failed`` hint as any rejected or blank
        # candidate. A successful non-table does not cover the section and
        # does not emit a second warning.
        payload["foreign_commands"] = list(foreign)
    return payload


@dataclass(frozen=True)
class _AlarmCandidate:
    """One active-alarm candidate read against its own table header.

    ``blank`` and ``reject`` fall through and stay declared. ``empty`` (a
    header with no rows, or an explicit ``NO alarm``) and ``rows`` stop the
    chain. ``foreign`` (no alarm-table header: ordinary logs, traps) and
    ``unparsed`` (a header whose rows do not fit its columns) are not alarm
    sources: they fall through and are not declared in ``inputs``.
    """

    kind: str
    rows: tuple[str, ...] = ()
    levels: tuple[str, ...] = ()


_NO_ALARM_TABLE = _AlarmCandidate("empty")
_NOT_ALARM_SOURCE = frozenset({"foreign", "unparsed"})


def _column_index(columns: Sequence[str], name: str) -> int | None:
    """Index of an exact column token, or None. Never raises."""
    for index, column in enumerate(columns):
        if column == name:
            return index
    return None


def _alarm_header_columns(line: str) -> tuple[str, ...] | None:
    """Lower-case column names up to an exact ``info`` token, or None.

    A regex hit whose tokens are not the column words (``Info:``, ``Info.``,
    ``Info-----``) is not a header. The line then stays non-table text, so
    the candidate is foreign or unparsed and the standard parse does not raise.
    """
    if _ALARM_TABLE_HEADER_RE.match(line) is None:
        return None
    tokens = [token.lower() for token in line.split()]
    info_at = _column_index(tokens, "info")
    if info_at is None:
        return None
    columns = tuple(tokens[: info_at + 1])
    if _column_index(columns, "level") is None:
        return None
    return columns


def _alarm_prefix_ok(names: Sequence[str], values: Sequence[str]) -> bool:
    """True when the fields before ``Level`` match this header.

    Three-column rows start with a slot index, four-column rows with slot
    and CPU, and multi-chassis rows with a chassis id then slot and CPU.
    Any other shape, including a wrapped Info line, does not fit.
    """
    if len(names) != len(values):
        return False
    for name, value in zip(names, values, strict=True):
        if name == "chassis":
            if _ALARM_CHASSIS_RE.fullmatch(value) is None:
                return False
        elif name in {"slot", "cpu"}:
            if _ALARM_INDEX_RE.fullmatch(value) is None:
                return False
        else:
            return False
    return True


def _alarm_row_level(line: str, columns: tuple[str, ...]) -> str | None:
    """Level word of a data row for this header, else None.

    ``Info`` is the free-text remainder. A continuation is not a row just
    because it contains ``ERROR``, ``WARNING``, or ``CRITICAL``: the fields
    before ``Level`` must be the chassis, slot, and CPU indexes named by the
    header. A missing ``Level`` column or an unknown level word is not a row.
    """
    level_at = _column_index(columns, "level")
    if level_at is None or not columns:
        return None
    parts = line.split(None, len(columns) - 1)
    if len(parts) != len(columns):
        return None
    if not _alarm_prefix_ok(columns[:level_at], parts[:level_at]):
        return None
    level = parts[level_at].upper()
    return level if level in _ALARM_LEVELS else None


def _read_alarm_candidate(text: str) -> _AlarmCandidate:
    if not text or not text.strip():
        return _AlarmCandidate("blank")
    if cli_rejected_message(text) is not None:
        return _AlarmCandidate("reject")
    columns: tuple[str, ...] | None = None
    saw_no_alarm = False
    leftover = False
    rows: list[str] = []
    levels: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or set(line) <= set("-*="):
            continue
        header = _alarm_header_columns(line)
        if header is not None:
            columns = header
            continue
        level = _alarm_row_level(line, columns) if columns is not None else None
        if level is not None:
            rows.append(line)
            levels.append(level)
        elif _NO_ALARM_RE.search(line):
            saw_no_alarm = True
        else:
            leftover = True
    if rows:
        # Lines that do not fit (wrapped Info text) are not extra alarms.
        return _AlarmCandidate("rows", tuple(rows), tuple(levels))
    if leftover:
        return _AlarmCandidate("unparsed" if columns is not None else "foreign")
    if columns is not None or saw_no_alarm:
        return _NO_ALARM_TABLE
    return _AlarmCandidate("foreign")


def _select_alarm_chain(
    outputs: dict[str, str],
    names: Sequence[str],
) -> tuple[_AlarmCandidate, tuple[str, ...], tuple[str, ...], str]:
    """Walk the candidate chain. Declare only blank, rejected, or alarm-table candidates.

    A later candidate is not merged after a valid table. Foreign or unparsed
    text is left out of ``inputs``. When no candidate is an alarm table, those
    names are returned separately so a successful non-table cannot cover the
    section or be described as an execution failure.

    The outcome is ``rows`` or ``empty`` only when a candidate stopped the
    chain. Blank and rejected text fall through. Falling off the end is
    ``unevaluated``, not a valid zero.
    """
    declared: list[str] = []
    foreign: list[str] = []
    for name in names:
        candidate = _read_alarm_candidate(_text(outputs, name))
        if candidate.kind in _NOT_ALARM_SOURCE:
            foreign.append(name)
            continue
        declared.append(name)
        if candidate.kind == "rows":
            return candidate, tuple(declared), (), "rows"
        if candidate.kind == "empty":
            return candidate, tuple(declared), (), "empty"
    return _AlarmCandidate("unevaluated"), tuple(declared), tuple(foreign), "unevaluated"


def _max_severity(levels: Sequence[str]) -> str | None:
    found = set(levels)
    for level in _ALARM_LEVELS:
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
