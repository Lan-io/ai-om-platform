"""Parser helpers with no vendor CLI semantics.

Used by standard (and only identical basic helpers). Not a vendor plugin (R1).
Default missing timezone is UTC+8 (lab / H3C / DPtech); Huawei previously
forked to UTC when a timestamp had no offset.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any, NamedTuple

SAMPLE_LIMIT = 8
EVENT_LIMIT = 200

DEFAULT_TZ = timezone(timedelta(hours=8))

MONTHS = {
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

_ISO_DT_RE = re.compile(
    r"(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})([+-]\d{2}:\d{2})?"
)
_TZ_OFFSET_RE = re.compile(r"([+-])(\d{2}):(\d{2})")


def output_text(outputs: dict[str, str] | None, name: str) -> str:
    if not outputs:
        return ""
    value = outputs.get(name)
    return value if isinstance(value, str) else ""


_NO_INFO_RE = re.compile(
    r"\bthere is no (?P<kind>\w+) information\b", re.IGNORECASE
)


def env_source(text: str, name: str, *, kind: str) -> str | None:
    """``name`` when ``text`` carries device output for ``kind``, else None.

    ``kind`` is the environment section being sourced
    (``"power"`` / ``"fan"`` / ``"temperature"``). Returns None when:
    the text is empty or blank; a "There is no <kind> information"
    notice for this section appears anywhere in the text (the section
    explicitly has no info); or every non-blank line is a notice line of
    any kind — nothing left to parse. A notice for a different section
    does not suppress this one.
    """
    if not text or not text.strip():
        return None
    lines = [line for line in text.splitlines() if line.strip()]
    notice_lines = 0
    for line in lines:
        m = _NO_INFO_RE.search(line)
        if not m:
            continue
        notice_lines += 1
        if m.group("kind").lower().rstrip("s") == kind:
            return None
    if notice_lines == len(lines):
        return None
    return name


def month_number(token: str | None) -> int | None:
    if not token:
        return None
    key = token[:1].upper() + token[1:].lower()
    return MONTHS.get(key)


def kv_line(text: str, key: str) -> str | None:
    m = re.search(rf"{key}\s*:\s*(.+)$", text, re.I | re.M)
    if not m:
        return None
    return m.group(1).strip()


def parse_tz_offset(value: str | None) -> timezone | None:
    if not value:
        return None
    m = _TZ_OFFSET_RE.fullmatch(value.strip())
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return timezone(
        sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))
    )


def parse_iso_datetime(
    value: Any, *, default_tz: timezone | None = None
) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    m = _ISO_DT_RE.search(value.strip())
    if not m:
        return None
    tz = parse_tz_offset(m.group(3)) or default_tz or DEFAULT_TZ
    try:
        dt = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    return dt.replace(tzinfo=tz)


def resolve_reference(
    now: datetime | None,
    device_time: Any,
    *,
    naive_tz: timezone | None = None,
) -> datetime:
    """24h-filter clock: explicit ``now``, else device time, else local now."""
    tz = naive_tz or DEFAULT_TZ
    if now is None:
        parsed = parse_iso_datetime(device_time, default_tz=tz)
        if parsed is not None:
            return parsed
        return datetime.now().astimezone()
    if now.tzinfo is None:
        return now.replace(tzinfo=tz)
    return now


def within_last_hours(ts: datetime, ref: datetime, hours: float = 24) -> bool:
    return ts >= ref - timedelta(hours=hours)


class RecentLogs(NamedTuple):
    time_filter: str
    count: int
    sample: list[str]
    parsed_any: bool
    events: list[str]


def filter_recent_lines(
    lines: Sequence[str],
    parse_ts: Callable[[str], datetime | None],
    ref: datetime,
    *,
    hours: float = 24,
    sample_limit: int = SAMPLE_LIMIT,
    event_limit: int = EVENT_LIMIT,
) -> RecentLogs:
    """Keep lines whose parsed time is within ``hours`` of ``ref``.

    Recent lines are ordered newest first by parsed time, whatever order the
    vendor buffer used (H3C logbuffer is oldest first). ``sample`` is the
    first ``sample_limit`` of them for display; ``events`` is every recent
    line up to ``event_limit`` and is the risk-engine input.
    If ``lines`` is non-empty but none parse: filter is ``none``, count 0.
    """
    parsed_any = False
    recent: list[tuple[datetime, str]] = []
    for line in lines:
        ts = parse_ts(line)
        if ts is None:
            continue
        parsed_any = True
        if within_last_hours(ts, ref, hours):
            recent.append((ts, line))
    if lines and not parsed_any:
        return RecentLogs("none", 0, [], False, [])
    ordered = [line for _ts, line in sorted(recent, key=lambda item: item[0], reverse=True)]
    return RecentLogs(
        "parsed" if parsed_any else "none",
        len(ordered),
        ordered[:sample_limit],
        parsed_any,
        ordered[:event_limit],
    )


def matching_lines(text: str, pattern: re.Pattern[str]) -> list[str]:
    events: list[str] = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line and pattern.search(line):
            events.append(line)
    return events


def iso_offset_colon(dt: datetime) -> str:
    """``strftime %z`` (``+0800``) → ``+08:00``."""
    raw = dt.strftime("%Y-%m-%d %H:%M:%S%z")
    if len(raw) >= 5 and raw[-5] in "+-":
        return f"{raw[:-2]}:{raw[-2:]}"
    return raw


def alarms_payload(
    *,
    active_lines: Sequence[str] | None = None,
    trap_count: int = 0,
    log_lines: Sequence[str] | None = None,
    time_filter: str,
    recent_count: int,
    sample: list[str],
    max_severity: str | None = None,
    events: Sequence[str] | None = None,
    inputs: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, Any]:
    active = list(active_lines or [])
    logs = list(log_lines or [])
    return {
        "active_count": len(active),
        "max_severity": max_severity,
        "active_sample": active,
        "trap_count": trap_count,
        "log_count": len(logs),
        "recent_log_count": len(logs),
        "recent_log_last_24h_count": recent_count,
        "recent_log_sample": sample,
        "recent_log_events": list(events or []),
        "time_filter": time_filter,
        "inputs": section_inputs(inputs),
    }


def section_inputs(inputs: Mapping[str, Sequence[str]] | None) -> dict[str, list[str]]:
    """Logical command names each parsed section reads (``meta.commands[].name``)."""
    return {key: list(names) for key, names in (inputs or {}).items()}
