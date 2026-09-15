"""Age labels and display-only device timestamps for daily risks.

Age comes only from LAN-38 ``consecutive_days`` / the report date chain.
Device timestamps in alarm text may be shown as 设备记录时间; they never
set first_seen or change 新增 / 历史未恢复. NTP unsync (or clock not
synced) drops those timestamps. Does not change deductions. Never calls a model.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from aion.parsers._common import (
    DEFAULT_TZ,
    iso_offset_colon,
    month_number,
    parse_iso_datetime,
    parse_tz_offset,
)

CLOCK_UNRELIABLE_NOTE = "时钟不可靠（NTP 未对齐，不采信设备时间）"

# Huawei log: Aug 14 2023 10:22:33+08:00
_HW_MON_TS = re.compile(
    r"(?:^|#)"
    r"(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
    r"(?P<day>\d{1,2})\s+(?P<year>\d{4})\s+"
    r"(?P<hh>\d{2}):(?P<mm>\d{2}):(?P<ss>\d{2})"
    r"(?P<tz>[+-]\d{2}:\d{2})?",
    re.IGNORECASE,
)

# H3C log: %Aug 14 08:43:20:084 2023
_H3C_MON_TS = re.compile(
    r"%?(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+"
    r"(?P<day>\d{1,2})\s+"
    r"(?P<hh>\d{2}):(?P<mm>\d{2}):(?P<ss>\d{2})(?::(?P<ms>\d+))?\s+"
    r"(?P<year>\d{4})",
    re.IGNORECASE,
)

# Slash clock in some alarm/log lines: 2022/06/01 19:59:25
_SLASH_TS = re.compile(
    r"(?P<year>\d{4})/(?P<month>\d{1,2})/(?P<day>\d{1,2})\s+"
    r"(?P<hh>\d{2}):(?P<mm>\d{2}):(?P<ss>\d{2})"
)


def parse_device_recorded_time(text: str | None) -> str | None:
    """Return a display timestamp from alarm/log text, or None.

    Display only. Callers must not use this as first_seen or trend age.
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    iso = parse_iso_datetime(raw)
    if iso is not None:
        return iso_offset_colon(iso)
    for parser in (_parse_huawei_month, _parse_h3c_month, _parse_slash):
        parsed = parser(raw)
        if parsed is not None:
            return iso_offset_colon(parsed)
    return None


def _parse_huawei_month(text: str) -> datetime | None:
    m = _HW_MON_TS.search(text)
    if not m:
        return None
    mon = month_number(m.group("mon"))
    if mon is None:
        return None
    tz = parse_tz_offset(m.group("tz")) or DEFAULT_TZ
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


def _parse_h3c_month(text: str) -> datetime | None:
    m = _H3C_MON_TS.search(text)
    if not m:
        return None
    mon = month_number(m.group("mon"))
    if mon is None:
        return None
    try:
        return datetime(
            int(m.group("year")),
            mon,
            int(m.group("day")),
            int(m.group("hh")),
            int(m.group("mm")),
            int(m.group("ss")),
            tzinfo=DEFAULT_TZ,
        )
    except ValueError:
        return None


def _parse_slash(text: str) -> datetime | None:
    m = _SLASH_TS.search(text)
    if not m:
        return None
    try:
        return datetime(
            int(m.group("year")),
            int(m.group("month")),
            int(m.group("day")),
            int(m.group("hh")),
            int(m.group("mm")),
            int(m.group("ss")),
            tzinfo=DEFAULT_TZ,
        )
    except ValueError:
        return None


def _sample_text(row: dict[str, Any]) -> str:
    for key in ("sample_full", "sample", "problem"):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def clock_unreliable_device_ids(
    analysis: dict[str, Any],
    *,
    ntp_unsync_ids: set[str] | None = None,
) -> set[str]:
    """Devices with ntp_unsync / clock not synced that day."""
    ids: set[str] = set(ntp_unsync_ids or ())
    for row in analysis.get("risks") or []:
        if not isinstance(row, dict):
            continue
        if row.get("code") == "ntp_unsync":
            device_id = str(row.get("device_id") or "")
            if device_id:
                ids.add(device_id)
    return ids


def _annotate_row(
    row: dict[str, Any],
    *,
    unreliable_ids: set[str],
) -> None:
    device_id = str(row.get("device_id") or "")
    unreliable = bool(device_id and device_id in unreliable_ids)
    row["clock_unreliable"] = unreliable
    parsed = parse_device_recorded_time(_sample_text(row))
    if unreliable:
        row.pop("device_recorded_time", None)
        row["clock_note"] = CLOCK_UNRELIABLE_NOTE
        return
    row.pop("clock_note", None)
    if parsed:
        row["device_recorded_time"] = parsed
    else:
        row.pop("device_recorded_time", None)


def _age_labels(row: dict[str, Any]) -> None:
    trend = row.get("trend")
    days = row.get("consecutive_days")
    if trend == "continuing":
        row["trend_label"] = "历史未恢复"
        if isinstance(days, int) and days >= 1:
            row["age_label"] = f"连续 {days} 天"
        else:
            row.pop("age_label", None)
        return
    if trend == "new":
        row["trend_label"] = "新增"
        row.pop("age_label", None)
        return
    row.pop("age_label", None)


def apply_risk_age(
    analysis: dict[str, Any],
    *,
    ntp_unsync_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Annotate risks after ``apply_day_trends``. Does not change deductions."""
    unreliable = clock_unreliable_device_ids(analysis, ntp_unsync_ids=ntp_unsync_ids)
    for row in analysis.get("inspected") or []:
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "")
        flag = bool(device_id and device_id in unreliable)
        row["clock_unreliable"] = flag
        if flag:
            row["clock_note"] = CLOCK_UNRELIABLE_NOTE
        else:
            row.pop("clock_note", None)
    for collection in ("risks", "alarm_lines"):
        for row in analysis.get(collection) or []:
            if not isinstance(row, dict):
                continue
            _age_labels(row)
            _annotate_row(row, unreliable_ids=unreliable)
    for bucket in ("new", "continuing", "resolved"):
        trend = analysis.get("trend")
        if not isinstance(trend, dict):
            break
        for row in trend.get(bucket) or []:
            if not isinstance(row, dict):
                continue
            if bucket == "continuing":
                row["status_label"] = "历史未恢复"
                days = row.get("consecutive_days")
                if isinstance(days, int) and days >= 1:
                    row["age_label"] = f"连续 {days} 天"
            elif bucket == "new":
                row["status_label"] = "新增"
            _annotate_row(row, unreliable_ids=unreliable)
            # Trend rows must never grow a first_seen from device clocks.
            row.pop("first_seen", None)
    for row in analysis.get("risks") or []:
        if isinstance(row, dict):
            row.pop("first_seen", None)
    analysis["clock_unreliable_note"] = CLOCK_UNRELIABLE_NOTE if unreliable else None
    return analysis
