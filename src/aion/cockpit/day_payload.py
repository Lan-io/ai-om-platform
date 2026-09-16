"""Assemble first-screen JSON from the index plus one day's analysis.json.

Does not change the SQLite schema. Does not SSH, collect, or call a model.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from aion.cockpit.index import parse_iso_date
from aion.cockpit.queries import (
    day_has_payload,
    load_day,
    load_devices,
    load_devices_between,
)
from aion.paths import daily_analysis_file, daily_inspection_html_file, registration_xlsx_file

_ALERT_LEVELS = ("P0", "P1", "P2")
_ALL_LEVELS = ("P0", "P1", "P2", "P3")
_SEV_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3, "采集失败": 4}
_SUMMARY_MAX = 80
_TREND_DAYS = 14


def _is_collect_fail(device: dict[str, Any]) -> bool:
    return device.get("basic_status") == "fail" or device.get("standard_status") == "fail"


def _risk_level(device: dict[str, Any]) -> str:
    return str(device.get("risk_level") or "").strip().upper()


def _clip(text: str, limit: int = _SUMMARY_MAX) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def load_analysis_json(root: Path, day: str) -> dict[str, Any] | None:
    """Read reports/<day>/analysis.json only. Missing or invalid → None."""
    try:
        day_d = parse_iso_date(day)
    except ValueError:
        return None
    path = daily_analysis_file(day_d, root)
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _hostname_and_summary(
    device_id: str, analysis: dict[str, Any] | None
) -> tuple[str, str]:
    hostname = device_id
    if not analysis:
        return hostname, ""
    for row in analysis.get("inspected") or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("device_id") or "").strip() != device_id:
            continue
        host = str(row.get("hostname") or "").strip()
        if host:
            hostname = host
        break
    risks: list[dict[str, Any]] = []
    for row in analysis.get("risks") or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("device_id") or "").strip() != device_id:
            continue
        risks.append(row)
        host = str(row.get("hostname") or "").strip()
        if host and hostname == device_id:
            hostname = host
    risks.sort(
        key=lambda row: _SEV_RANK.get(str(row.get("severity") or "").upper(), 9)
    )
    problems: list[str] = []
    for row in risks:
        problem = str(row.get("problem") or "").strip()
        if problem:
            problems.append(problem)
    return hostname, _clip("；".join(problems))


def _alert_row(device: dict[str, Any], analysis: dict[str, Any] | None) -> dict[str, Any] | None:
    device_id = str(device.get("device_id") or "").strip()
    if not device_id:
        return None
    level = _risk_level(device)
    collect_fail = _is_collect_fail(device)
    if level not in _ALERT_LEVELS and not collect_fail:
        return None
    display = level if level in _ALERT_LEVELS else "采集失败"
    hostname, summary = _hostname_and_summary(device_id, analysis)
    if not summary and collect_fail:
        summary = "采集失败"
    return {
        "device_id": device_id,
        "hostname": hostname,
        "level": display,
        "summary": summary,
    }


def _empty_levels() -> dict[str, int]:
    return {"P0": 0, "P1": 0, "P2": 0, "P3": 0}


def _empty_ring() -> dict[str, int]:
    return {"P0": 0, "P1": 0, "P2": 0, "P3": 0, "none": 0}


def _trend(
    conn: sqlite3.Connection, selected: date
) -> dict[str, list[Any]]:
    start = selected - timedelta(days=_TREND_DAYS - 1)
    rows = load_devices_between(conn, start.isoformat(), selected.isoformat())
    by_day: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        key = str(row.get("day") or "")
        by_day.setdefault(key, []).append(row)
    dates: list[str] = []
    abnormal: list[int] = []
    p0_p1: list[int] = []
    for offset in range(_TREND_DAYS):
        key = (start + timedelta(days=offset)).isoformat()
        dates.append(key)
        seen_abn: set[str] = set()
        seen_hot: set[str] = set()
        for item in by_day.get(key, []):
            device_id = str(item.get("device_id") or "")
            if not device_id:
                continue
            level = _risk_level(item)
            if level in _ALL_LEVELS or _is_collect_fail(item):
                seen_abn.add(device_id)
            if level in ("P0", "P1"):
                seen_hot.add(device_id)
        abnormal.append(len(seen_abn))
        p0_p1.append(len(seen_hot))
    return {"dates": dates, "abnormal": abnormal, "p0_p1": p0_p1}


def build_day_payload(
    conn: sqlite3.Connection,
    root: Path,
    day: str,
) -> dict[str, Any]:
    selected = parse_iso_date(day)
    day_row = load_day(conn, day)
    missing = not day_has_payload(day_row)
    devices = load_devices(conn, day) if not missing else []
    analysis = load_analysis_json(root, day) if not missing else None

    ring = _empty_ring()
    levels = _empty_levels()
    for item in devices:
        level = _risk_level(item)
        if level in _ALL_LEVELS:
            ring[level] += 1
            levels[level] += 1
        else:
            ring["none"] += 1

    alerts: list[dict[str, Any]] = []
    for item in devices:
        row = _alert_row(item, analysis)
        if row is not None:
            alerts.append(row)
    alerts.sort(
        key=lambda row: (
            _SEV_RANK.get(str(row.get("level") or ""), 9),
            str(row.get("hostname") or ""),
        )
    )

    inspected = len(devices)
    alert_count = len(alerts)
    if missing:
        health = "无当日数据"
    else:
        health = f"{inspected} 台已巡检 · {alert_count} 台有告警"

    html_path = daily_inspection_html_file(selected, root)
    xlsx_path = registration_xlsx_file(selected, root)
    has_html = bool(day_row and day_row.get("has_daily_inspection_html")) and html_path.is_file()
    has_xlsx = bool(day_row and day_row.get("has_registration_xlsx")) and xlsx_path.is_file()

    return {
        "day": day,
        "missing": missing,
        "health_sentence": health,
        "inspected_count": inspected,
        "alert_count": alert_count,
        "exports": {"html": has_html, "xlsx": has_xlsx},
        "ring": ring,
        "alerts": alerts,
        "trend": _trend(conn, selected),
        "levels": levels,
    }
