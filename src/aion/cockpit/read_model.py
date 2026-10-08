"""Assemble cockpit read-model objects from index + analysis + inventory.

Consumer-side only. Does not import analysis/risk_engine, collect, ssh,
profiles, parsers, or vendors. Does not ALTER the SQLite schema.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from aion.cockpit.index import is_valid_analysis
from aion.cockpit.models import (
    DISPLAY_STATUSES,
    DaySummary,
    DeviceDay,
    DisplayStatus,
    RiskEvent,
    worst_status,
)
from aion.cockpit.queries import (
    get_schema_version,
    load_day,
    load_devices,
    open_index_readonly,
)
from aion.inventory import InventoryError, load_inventory
from aion.paths import (
    cockpit_index_file,
    daily_analysis_file,
    daily_inspection_html_file,
    data_day_dir,
    registration_xlsx_file,
    reports_day_dir,
)

_ATTENTION_STATUSES = frozenset({"critical", "warning", "collect_failed"})
_HIGH_RISK = frozenset({"P0", "P1", "P2"})
_SEV_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _worst_severity(*values: Any) -> str | None:
    best: str | None = None
    best_rank = 99
    for value in values:
        if value is None:
            continue
        text = str(value).strip().upper()
        rank = _SEV_RANK.get(text)
        if rank is None:
            continue
        if rank < best_rank:
            best = text
            best_rank = rank
    return best
_PASS_INSPECTED = (
    "backup_status",
    "backup_status_label",
    "backup_change_summary",
    "backup_previous_date",
    "cpu_percent",
    "memory_percent",
    "cpu_delta",
    "memory_delta",
)
# Existing analysis.json keys only. Do not invent collect-side names.
_PASS_NTP = (
    "clock_note",
    "ntp_status",
    "clock_status",
    "ntp_synchronized",
)
_HISTORY_DEFAULT_DAYS = 14
_HISTORY_MAX_DAYS = 90


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _load_json_object(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def load_inventory_meta(
    root: Path, program_root: Path | None = None
) -> list[dict[str, Any]]:
    path = root / "docs" / "device-inventory.json"
    if not path.is_file() and program_root is not None:
        alt = Path(program_root) / "docs" / "device-inventory.json"
        if alt.is_file():
            path = alt
    try:
        rows = load_inventory(path)
    except InventoryError:
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        device_id = _as_text(row.get("id"))
        if not device_id:
            continue
        enabled = row.get("enabled", True)
        out.append(
            {
                "id": device_id,
                "hostname": _as_text(row.get("hostname")),
                "management_ip": _as_text(row.get("management_ip")),
                "vendor": _as_text(row.get("vendor")),
                "role": _as_text(row.get("role")),
                "site": _as_text(row.get("site")),
                "enabled": enabled if isinstance(enabled, bool) else True,
            }
        )
    return out


def load_analysis(root: Path, day: date) -> dict[str, Any] | None:
    data = _load_json_object(daily_analysis_file(day, root))
    if data is not None and is_valid_analysis(data):
        return data
    return None


def _index_by_device(rows: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _as_text(row.get("device_id"))
        if device_id and device_id not in out:
            out[device_id] = row
    return out


def _group_by_device(rows: Any) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(rows, list):
        return out
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _as_text(row.get("device_id"))
        if not device_id:
            continue
        out.setdefault(device_id, []).append(row)
    return out


def _risk_event(device_id: str, row: dict[str, Any]) -> RiskEvent:
    consecutive = row.get("consecutive_days")
    return RiskEvent(
        device_id=device_id,
        severity=_as_text(row.get("severity")),
        code=_as_text(row.get("code")),
        problem=_as_text(row.get("problem")),
        impact=_as_text(row.get("impact")),
        recommendation=_as_text(row.get("recommendation")),
        hostname=_as_text(row.get("hostname")),
        management_ip=_as_text(row.get("management_ip")),
        vendor=_as_text(row.get("vendor")),
        role=_as_text(row.get("role")),
        port=_as_text(row.get("port")),
        trend_status=_as_text(row.get("status")),
        trend_status_label=_as_text(row.get("status_label")),
        consecutive_days=_as_int(consecutive),
        clock_unreliable=_as_bool(row.get("clock_unreliable")),
        device_recorded_time=_as_text(row.get("device_recorded_time")),
    )


def _collect_failed(basic_status: str | None, standard_status: str | None) -> bool:
    return basic_status == "fail" or standard_status == "fail"


def _collect_ok(basic_status: str | None, standard_status: str | None) -> bool:
    return basic_status == "ok" or standard_status == "ok"


def _device_clock_unreliable(
    inspected_row: dict[str, Any] | None,
    risk_rows: list[dict[str, Any]],
) -> bool | None:
    """Read-only: inspected[] first, then risk rows. Missing stays None."""
    if inspected_row is not None and "clock_unreliable" in inspected_row:
        flag = _as_bool(inspected_row.get("clock_unreliable"))
        if flag is not None:
            return flag
    seen_false = False
    for row in risk_rows:
        flag = _as_bool(row.get("clock_unreliable"))
        if flag is True:
            return True
        if flag is False:
            seen_false = True
    if seen_false:
        return False
    return None


def _device_recorded_time(
    inspected_row: dict[str, Any] | None,
    risk_rows: list[dict[str, Any]],
) -> str | None:
    text = _as_text((inspected_row or {}).get("device_recorded_time"))
    if text:
        return text
    for row in risk_rows:
        text = _as_text(row.get("device_recorded_time"))
        if text:
            return text
    return None


def display_status(
    *,
    data_present: bool,
    reports_present: bool,
    in_inventory: bool,
    has_index_row: bool,
    in_analysis: bool,
    basic_status: str | None,
    standard_status: str | None,
    risk_level: str | None,
    has_parse_warnings: bool,
    analysis_corrupted: bool = False,
) -> DisplayStatus:
    """First-match-wins mapping from LAN-48. Does not invent deductions."""
    if not data_present and not reports_present:
        return "no_data"
    if in_inventory and not has_index_row and not in_analysis:
        return "not_run"
    if _collect_failed(basic_status, standard_status):
        return "collect_failed"
    if risk_level == "P0":
        return "critical"
    if risk_level in ("P1", "P2"):
        return "warning"
    if risk_level == "P3":
        return "info"
    if has_parse_warnings:
        return "parse_warning"
    if analysis_corrupted:
        return "not_run"
    if _collect_ok(basic_status, standard_status) or in_analysis:
        return "healthy"
    return "not_run"


def _empty_status_counts() -> dict[str, int]:
    return {name: 0 for name in DISPLAY_STATUSES}


def _device_ids(
    inventory: list[dict[str, Any]],
    index_rows: list[dict[str, Any]],
    inspected: dict[str, dict[str, Any]],
    risks: dict[str, list[dict[str, Any]]],
    warnings: dict[str, list[dict[str, Any]]],
) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    for row in inventory:
        device_id = row["id"]
        if device_id not in seen:
            ordered.append(device_id)
            seen.add(device_id)
    index_extras: set[str] = set()
    for row in (index_rows or []):
        device_id = _as_text(row.get("device_id"))
        if device_id:
            index_extras.add(device_id)
    extras = sorted(index_extras | set(inspected) | set(risks) | set(warnings))
    for device_id in extras:
        text = str(device_id)
        if text not in seen:
            ordered.append(text)
            seen.add(text)
    return ordered


def assemble_device_day(
    *,
    day: date,
    device_id: str,
    data_present: bool,
    reports_present: bool,
    inventory_row: dict[str, Any] | None,
    index_row: dict[str, Any] | None,
    inspected_row: dict[str, Any] | None,
    risk_rows: list[dict[str, Any]],
    warning_rows: list[dict[str, Any]],
    analysis_corrupted: bool = False,
) -> DeviceDay:
    in_inventory = inventory_row is not None
    in_analysis = inspected_row is not None or bool(risk_rows)
    basic_status = _as_text((index_row or {}).get("basic_status"))
    standard_status = _as_text((index_row or {}).get("standard_status"))
    if basic_status is None and inspected_row is not None:
        basic_status = _as_text(inspected_row.get("basic_status"))
    if standard_status is None and inspected_row is not None:
        standard_status = _as_text(inspected_row.get("standard_status"))
    risk_level = _as_text((index_row or {}).get("risk_level"))
    if risk_level is None and inspected_row is not None:
        risk_level = _as_text(inspected_row.get("worst_severity"))
    if risk_rows:
        row_sevs = [r.get("severity") for r in risk_rows if isinstance(r, dict)]
        risk_level = _worst_severity(risk_level, *row_sevs)
    has_parse_warnings = bool(warning_rows)
    status = display_status(
        data_present=data_present,
        reports_present=reports_present,
        in_inventory=in_inventory,
        has_index_row=index_row is not None,
        in_analysis=in_analysis,
        basic_status=basic_status,
        standard_status=standard_status,
        risk_level=risk_level,
        has_parse_warnings=has_parse_warnings,
        analysis_corrupted=analysis_corrupted,
    )
    hostname = _as_text((inventory_row or {}).get("hostname"))
    management_ip = _as_text((inventory_row or {}).get("management_ip"))
    vendor = _as_text((inventory_row or {}).get("vendor"))
    role = _as_text((inventory_row or {}).get("role"))
    if inspected_row is not None:
        hostname = _as_text(inspected_row.get("hostname")) or hostname
        management_ip = _as_text(inspected_row.get("management_ip")) or management_ip
        vendor = _as_text(inspected_row.get("vendor")) or vendor
        role = _as_text(inspected_row.get("role")) or role
    passed: dict[str, Any] = {}
    if inspected_row is not None:
        for key in _PASS_INSPECTED:
            if key not in inspected_row:
                continue
            raw = inspected_row.get(key)
            if raw is None or raw == "":
                continue
            passed[key] = raw
    ntp_pass: dict[str, Any] = {}
    source = inspected_row or {}
    for key in _PASS_NTP:
        if key not in source:
            continue
        raw = source.get(key)
        if raw is None or raw == "":
            continue
        ntp_pass[key] = raw
    return DeviceDay(
        device_id=device_id,
        date=day.isoformat(),
        status=status,
        parse_warning=has_parse_warnings,
        hostname=hostname,
        management_ip=management_ip,
        vendor=vendor,
        role=role,
        site=_as_text((inventory_row or {}).get("site")),
        enabled=(inventory_row or {}).get("enabled") if in_inventory else None,
        basic_status=basic_status,
        standard_status=standard_status,
        risk_level=risk_level,
        risks=[_risk_event(device_id, row) for row in risk_rows],
        parse_warnings=list(warning_rows),
        backup_status=_as_text(passed.get("backup_status")),
        backup_status_label=_as_text(passed.get("backup_status_label")),
        backup_change_summary=_as_text(passed.get("backup_change_summary")),
        backup_previous_date=_as_text(passed.get("backup_previous_date")),
        cpu_percent=_as_float(passed.get("cpu_percent")),
        memory_percent=_as_float(passed.get("memory_percent")),
        cpu_delta=_as_float(passed.get("cpu_delta")),
        memory_delta=_as_float(passed.get("memory_delta")),
        clock_unreliable=_device_clock_unreliable(inspected_row, risk_rows),
        device_recorded_time=_device_recorded_time(inspected_row, risk_rows),
        clock_note=_as_text(ntp_pass.get("clock_note")),
        ntp_status=_as_text(ntp_pass.get("ntp_status")),
        clock_status=_as_text(ntp_pass.get("clock_status")),
        ntp_synchronized=_as_bool(ntp_pass.get("ntp_synchronized")),
    )


def assemble_day(
    root: Path,
    day: date,
    *,
    conn: sqlite3.Connection | None = None,
    inventory: list[dict[str, Any]] | None = None,
    program_root: Path | None = None,
    load_details: bool = False,
) -> DaySummary:
    day_key = day.isoformat()
    data_present = data_day_dir(day, root).is_dir()
    reports_present = reports_day_dir(day, root).is_dir()
    html_present = daily_inspection_html_file(day, root).is_file()
    xlsx_present = registration_xlsx_file(day, root).is_file()
    inv = (
        inventory
        if inventory is not None
        else load_inventory_meta(root, program_root=program_root)
    )
    inv_by_id = {row["id"]: row for row in inv}

    index_devices: list[dict[str, Any]] | None = None
    day_row: dict[str, Any] | None = None
    schema_ver = 1
    owns_conn = False
    active = conn
    if active is None:
        active = open_index_readonly(cockpit_index_file(root))
        owns_conn = active is not None
    try:
        if active is not None:
            schema_ver = get_schema_version(active)
            day_row = load_day(active, day_key)
            if day_row is not None:
                index_devices = load_devices(active, day_key)
    finally:
        if owns_conn and active is not None:
            active.close()

    v2_index_valid = False
    inspected_map: dict[str, dict[str, Any]] = {}
    risks_map: dict[str, list[dict[str, Any]]] = {}
    warnings_map: dict[str, list[dict[str, Any]]] = {}

    if (
        schema_ver >= 2
        and day_row is not None
        and day_row.get("rebuilt_at") is not None
        and index_devices is not None
    ):
        projection_ok = True
        if (
            day_row.get("has_analysis_json") == 1
            and day_row.get("high_risk_count") is None
            and day_row.get("analysis_health_score") is None
        ):
            projection_ok = False

        temp_inspected: dict[str, dict[str, Any]] = {}
        temp_risks: dict[str, list[dict[str, Any]]] = {}
        temp_warnings: dict[str, list[dict[str, Any]]] = {}

        for row in index_devices:
            dev_id = str(row.get("device_id") or "").strip()
            if not dev_id:
                continue

            raw_insp = row.get("inspected")
            if raw_insp is not None:
                try:
                    parsed_insp = json.loads(raw_insp)
                    if not isinstance(parsed_insp, dict):
                        projection_ok = False
                        break
                    temp_inspected[dev_id] = parsed_insp
                except Exception:
                    projection_ok = False
                    break

            raw_r = row.get("risks")
            if raw_r is not None:
                try:
                    parsed_r = json.loads(raw_r)
                    if not isinstance(parsed_r, list) or any(
                        not isinstance(x, dict) for x in parsed_r
                    ):
                        projection_ok = False
                        break
                    temp_risks[dev_id] = parsed_r
                except Exception:
                    projection_ok = False
                    break

            raw_w = row.get("parse_warnings")
            if raw_w is not None:
                try:
                    parsed_w = json.loads(raw_w)
                    if not isinstance(parsed_w, list) or any(
                        not isinstance(x, dict) for x in parsed_w
                    ):
                        projection_ok = False
                        break
                    temp_warnings[dev_id] = parsed_w
                except Exception:
                    projection_ok = False
                    break

        if projection_ok:
            v2_index_valid = True
            inspected_map = temp_inspected
            risks_map = temp_risks
            warnings_map = temp_warnings

    should_load_analysis = load_details or not v2_index_valid

    analysis: dict[str, Any] | None = None
    has_analysis = False
    inspected_count: int | None = None
    high_risk: int | None = None
    info_count: int | None = None
    risk_total: int | None = None
    health: int | None = None
    analysis_level: str | None = None

    if should_load_analysis:
        analysis = load_analysis(root, day)
        has_analysis = analysis is not None
        if has_analysis and analysis is not None:
            inspected_map = _index_by_device(analysis.get("inspected"))
            risks_map = _group_by_device(analysis.get("risks"))
            warnings_map = _group_by_device(analysis.get("parse_warnings"))
            inspected_count = _as_int(analysis.get("inspected_count"))
            if inspected_count is None:
                inspected_count = len(inspected_map)
            health = _as_int(analysis.get("health_score"))
            analysis_level = _as_text(analysis.get("risk_level"))
    else:
        if day_row is not None:
            has_analysis = (
                day_row.get("high_risk_count") is not None
                or day_row.get("analysis_health_score") is not None
            )
            if has_analysis:
                inspected_count = _as_int(day_row.get("inspected_count"))
                if inspected_count is None:
                    inspected_count = len(inspected_map)
                high_risk = _as_int(day_row.get("high_risk_count"))
                info_count = _as_int(day_row.get("info_risk_count"))
                risk_total = _as_int(day_row.get("risk_total"))
                health = _as_int(day_row.get("analysis_health_score"))
                analysis_level = _as_text(day_row.get("analysis_risk_level"))

    index_by_id = {
        str(row["device_id"]): row
        for row in (index_devices or [])
        if row.get("device_id")
    }
    if not v2_index_valid and has_analysis:
        index_by_id = {
            dev_id: {k: v for k, v in row.items() if k != "risk_level"}
            for dev_id, row in index_by_id.items()
        }

    analysis_corrupted = (
        daily_analysis_file(day, root).is_file()
        or (day_row is not None and day_row.get("has_analysis_json") == 1)
    ) and not has_analysis

    devices = [
        assemble_device_day(
            day=day,
            device_id=device_id,
            data_present=data_present,
            reports_present=reports_present,
            inventory_row=inv_by_id.get(device_id),
            index_row=index_by_id.get(device_id),
            inspected_row=inspected_map.get(device_id),
            risk_rows=risks_map.get(device_id, []),
            warning_rows=warnings_map.get(device_id, []),
            analysis_corrupted=analysis_corrupted,
        )
        for device_id in _device_ids(
            inv, index_devices or [], inspected_map, risks_map, warnings_map
        )
    ]

    status_counts = _empty_status_counts()
    for item in devices:
        status_counts[item.status] = status_counts.get(item.status, 0) + 1

    no_source = not data_present and not reports_present
    attempted: int | None
    failed: int | None
    not_run: int | None

    if no_source:
        attempted = None
        inspected_count = None
        failed = None
        not_run = None
        high_risk = None
        info_count = None
        risk_total = None
        day_status: DisplayStatus = "no_data"
    else:
        attempted = sum(
            1
            for item in devices
            if item.basic_status in ("ok", "fail")
            or item.standard_status in ("ok", "fail")
        )
        failed = status_counts["collect_failed"]
        not_run = status_counts["not_run"]
        if has_analysis:
            if high_risk is None or info_count is None or risk_total is None:
                high_ids = {
                    item.device_id
                    for item in devices
                    if item.risk_level in _HIGH_RISK
                }
                info_ids = {
                    item.device_id for item in devices if item.risk_level == "P3"
                }
                high_risk = len(high_ids)
                info_count = len(info_ids)
                risk_total = len(high_ids | info_ids)
        else:
            inspected_count = sum(1 for item in devices if _collect_ok(
                item.basic_status, item.standard_status
            ))
            high_risk = None
            info_count = None
        day_status = worst_status([item.status for item in devices]) if devices else "not_run"
        if analysis_corrupted and day_status == "healthy":
            day_status = "not_run"

    return DaySummary(
        date=day_key,
        day_status=day_status,
        data_present=data_present,
        reports_present=reports_present,
        has_analysis=has_analysis,
        has_daily_inspection_html=html_present,
        has_registration_xlsx=xlsx_present,
        inventory_total=len(inv),
        attempted=attempted,
        inspected=inspected_count,
        failed=failed,
        not_run=not_run,
        high_risk=high_risk,
        info=info_count,
        risk_total=risk_total,
        status_counts=status_counts,
        devices=devices,
        analysis_health_score=health,
        analysis_risk_level=analysis_level,
    )


def assemble_overview(
    root: Path, day: date, *, program_root: Path | None = None
) -> dict[str, Any]:
    summary = assemble_day(root, day, program_root=program_root, load_details=False)
    payload = summary.to_dict(include_devices=False)
    payload["attention"] = [
        item.to_dict(compact=True)
        for item in summary.devices
        if item.status in _ATTENTION_STATUSES
    ]
    return payload


def assemble_device(
    root: Path,
    day: date,
    device_id: str,
    *,
    conn: sqlite3.Connection | None = None,
    program_root: Path | None = None,
    load_details: bool = True,
) -> DeviceDay | None:
    summary = assemble_day(
        root,
        day,
        conn=conn,
        program_root=program_root,
        load_details=load_details,
    )
    for item in summary.devices:
        if item.device_id == device_id:
            return item
    return None


def _history_span(end: date, days: int) -> list[date]:
    n = max(1, days)
    start = end - timedelta(days=n - 1)
    out: list[date] = []
    cursor = start
    while cursor <= end:
        out.append(cursor)
        cursor += timedelta(days=1)
    return out


def clamp_history_days(raw: int | None) -> int:
    if raw is None:
        return _HISTORY_DEFAULT_DAYS
    if raw < 1:
        return 1
    if raw > _HISTORY_MAX_DAYS:
        return _HISTORY_MAX_DAYS
    return raw


def assemble_history(
    root: Path,
    end: date,
    days: int,
    *,
    program_root: Path | None = None,
) -> dict[str, Any]:
    span = _history_span(end, clamp_history_days(days))
    inventory = load_inventory_meta(root, program_root=program_root)
    conn = open_index_readonly(cockpit_index_file(root))
    try:
        summaries = [
            assemble_day(
                root,
                item,
                conn=conn,
                inventory=inventory,
                program_root=program_root,
                load_details=False,
            )
            for item in span
        ]
    finally:
        if conn is not None:
            conn.close()
    by_id: dict[str, dict[str, Any]] = {}
    for row in inventory:
        by_id[row["id"]] = {
            "device_id": row["id"],
            "hostname": row.get("hostname"),
            "vendor": row.get("vendor"),
            "role": row.get("role"),
            "site": row.get("site"),
            "cells": [],
        }
    for summary in summaries:
        seen: set[str] = set()
        for item in summary.devices:
            seen.add(item.device_id)
            slot = by_id.get(item.device_id)
            if slot is None:
                slot = {
                    "device_id": item.device_id,
                    "hostname": item.hostname,
                    "vendor": item.vendor,
                    "role": item.role,
                    "site": item.site,
                    "cells": [],
                }
                by_id[item.device_id] = slot
            slot["cells"].append(item.to_cell())
        for device_id, slot in by_id.items():
            if device_id not in seen:
                slot["cells"].append(
                    {
                        "date": summary.date,
                        "status": summary.day_status if not summary.data_present and not summary.reports_present else "not_run",
                        "parse_warning": False,
                    }
                )
    devices = []
    for row in inventory:
        devices.append(by_id.pop(row["id"]))
    for device_id in sorted(by_id):
        devices.append(by_id[device_id])
    return {
        "end": end.isoformat(),
        "days": [item.isoformat() for item in span],
        "devices": devices,
    }


def assemble_device_history(
    root: Path,
    device_id: str,
    end: date,
    days: int,
    *,
    program_root: Path | None = None,
) -> dict[str, Any] | None:
    inventory = load_inventory_meta(root, program_root=program_root)
    known = any(row["id"] == device_id for row in inventory)
    span = _history_span(end, clamp_history_days(days))
    items: list[DeviceDay] = []
    conn = open_index_readonly(cockpit_index_file(root))
    try:
        for day in span:
            found = assemble_device(
                root,
                day,
                device_id,
                conn=conn,
                program_root=program_root,
                load_details=False,
            )
            if found is not None:
                items.append(found)
                known = True
    finally:
        if conn is not None:
            conn.close()
    if not known and not items:
        return None
    hostname = next((row.get("hostname") for row in inventory if row["id"] == device_id), None)
    if hostname is None and items:
        hostname = items[-1].hostname
    return {
        "device_id": device_id,
        "hostname": hostname,
        "end": end.isoformat(),
        "days": [item.isoformat() for item in span],
        "history": [item.to_dict() for item in items],
    }
