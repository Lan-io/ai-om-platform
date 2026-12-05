"""Compare today's analysis with yesterday's reports/*/analysis.json.

Classifies risks as 新增 / 历史未恢复 / 今日消失 and records CPU/memory
percentage-point deltas. Missing or unreadable yesterday analysis skips
trends and does not fail. Does not change risk deductions or thresholds.
Never calls a model.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from aion.analysis.alarm_text import normalize_ifname, port_down_port_problem
from aion.analysis.load_day import as_float
from aion.paths import daily_analysis_file

STATUS_NEW = "new"
STATUS_CONTINUING = "continuing"
STATUS_RESOLVED = "resolved"

STATUS_LABELS = {
    STATUS_NEW: "新增",
    STATUS_CONTINUING: "历史未恢复",
    STATUS_RESOLVED: "今日消失",
}

_PORT_CODES = frozenset(
    {
        "alarm_port_down",
        "alarm_optical_remove",
        "alarm_optical_invalid",
        "alarm_optical_rx_low",
        "alarm_half_duplex",
    }
)

_SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

RiskKey = tuple[str, str, str]


def previous_date(day: date) -> date:
    return day - timedelta(days=1)


def load_previous_analysis(day: date, root: Path) -> dict[str, Any] | None:
    """Return yesterday's analysis.json object, or None if missing/unreadable."""
    path = daily_analysis_file(previous_date(day), root)
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        return None
    if not isinstance(data, dict):
        return None
    return data


def empty_trend(previous_iso: str, *, available: bool) -> dict[str, Any]:
    return {
        "available": available,
        "previous_date": previous_iso,
        "new": [],
        "continuing": [],
        "resolved": [],
        "counts": {"new": 0, "continuing": 0, "resolved": 0},
        "resources": [],
    }


def ports_from_risk(row: dict[str, Any]) -> list[str]:
    raw_ports = row.get("ports")
    found: list[str] = []
    if isinstance(raw_ports, list):
        for item in raw_ports:
            text = str(item or "").strip()
            if text:
                found.append(text)
    port = row.get("port")
    if isinstance(port, str) and port.strip():
        found.append(port.strip())
    seen: set[str] = set()
    out: list[str] = []
    for name in found:
        key = normalize_ifname(name)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(name.strip())
    return out


def risk_keys(row: dict[str, Any]) -> list[RiskKey]:
    device_id = str(row.get("device_id") or "")
    code = str(row.get("code") or "")
    if not device_id or not code:
        return []
    if code in _PORT_CODES:
        ports = ports_from_risk(row)
        if ports:
            return [(device_id, code, normalize_ifname(name)) for name in ports]
    return [(device_id, code, "")]


def _index_risks(rows: list[Any]) -> dict[RiskKey, dict[str, Any]]:
    index: dict[RiskKey, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key in risk_keys(row):
            index[key] = row
    return index


def _consecutive_days(yesterday_row: dict[str, Any] | None, port_key: str = "") -> int:
    if yesterday_row is None:
        return 1
    raw = yesterday_row.get("consecutive_days")
    # LAN-172: a grouped port-down row holds several ports; its consecutive_days is
    # the oldest port's. Use the port's own count when yesterday stored one.
    per_port = yesterday_row.get("port_consecutive_days")
    if port_key and isinstance(per_port, dict) and port_key in per_port:
        raw = per_port[port_key]
    if isinstance(raw, bool) or raw is None:
        return 2
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return 2
    if n < 1:
        return 2
    return n + 1


def _sort_trend_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows.sort(
        key=lambda row: (
            _SEV_ORDER.get(str(row.get("severity")), 9),
            str(row.get("hostname") or ""),
            str(row.get("code") or ""),
            str(row.get("port") or ""),
        )
    )
    return rows


def _repeat_for_port(row: dict[str, Any], port_key: str) -> int | None:
    """Return that port's own count, or None when the row cannot say it safely."""
    raw = row.get("port_repeats")
    if not isinstance(raw, list) or not port_key:
        return None
    found: int | None = None
    for item in raw:
        if not isinstance(item, dict):
            return None
        name = str(item.get("port") or "").strip()
        if not name or normalize_ifname(name) != port_key:
            continue
        value = item.get("repeat_count")
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            return None
        if found is not None and found != value:
            return None
        found = value
    return found


def _port_down_entry_problem(
    row: dict[str, Any],
    *,
    display_port: str,
    port_key: str,
) -> str:
    """One trend row: this port and this port's count, never the group sentence."""
    count = _repeat_for_port(row, port_key)
    if count is not None:
        return port_down_port_problem(display_port, count)
    ports = ports_from_risk(row)
    problem = str(row.get("problem") or "")
    mentions_other = any(
        name and normalize_ifname(name) != port_key and name in problem for name in ports
    )
    if len(ports) > 1 or mentions_other or not problem.strip():
        return port_down_port_problem(display_port, None)
    return problem


def _entry(
    row: dict[str, Any],
    *,
    status: str,
    key: RiskKey,
    consecutive_days: int | None,
) -> dict[str, Any]:
    device_id, code, port_key = key
    display_port = ""
    if port_key:
        for name in ports_from_risk(row):
            if normalize_ifname(name) == port_key:
                display_port = name
                break
        if not display_port:
            display_port = port_key
    elif isinstance(row.get("port"), str) and row.get("port"):
        display_port = str(row.get("port"))
    problem = row.get("problem") or ""
    if code == "alarm_port_down" and port_key:
        problem = _port_down_entry_problem(
            row,
            display_port=display_port or port_key,
            port_key=port_key,
        )
    item: dict[str, Any] = {
        "device_id": row.get("device_id") or device_id,
        "hostname": row.get("hostname") or "",
        "management_ip": row.get("management_ip") or "",
        "vendor": row.get("vendor") or "",
        "role": row.get("role") or "",
        "severity": row.get("severity") or "",
        "code": code,
        "port": display_port or None,
        "problem": problem,
        "status": status,
        "status_label": STATUS_LABELS[status],
    }
    if consecutive_days is not None:
        item["consecutive_days"] = consecutive_days
    return item


def _delta(today: float | None, previous: float | None) -> float | None:
    if today is None or previous is None:
        return None
    return round(today - previous, 1)


def _as_list(value: Any) -> list[Any]:
    """Yesterday's file is input, not trusted: a non-list field reads as empty (LAN-172)."""
    return value if isinstance(value, list) else []


def _previous_metrics(previous: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}

    def ensure(device_id: str) -> dict[str, Any]:
        row = out.get(device_id)
        if row is None:
            row = {"cpu": None, "memory": None}
            out[device_id] = row
        return row

    for row in _as_list(previous.get("inspected")):
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "")
        if not device_id:
            continue
        slot = ensure(device_id)
        if slot["cpu"] is None:
            slot["cpu"] = as_float(row.get("cpu_percent"))
        if slot["memory"] is None:
            slot["memory"] = as_float(row.get("memory_percent"))
    for source, metric in (("top_cpu", "cpu"), ("top_memory", "memory")):
        for row in _as_list(previous.get(source)):
            if not isinstance(row, dict):
                continue
            device_id = str(row.get("device_id") or "")
            if not device_id:
                continue
            slot = ensure(device_id)
            if slot[metric] is None:
                slot[metric] = as_float(row.get("value"))
    return out


def _resource_rows(
    inspected: list[Any],
    previous_metrics: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in inspected:
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "")
        if not device_id:
            continue
        cpu_today = as_float(row.get("cpu_percent"))
        mem_today = as_float(row.get("memory_percent"))
        prior = previous_metrics.get(device_id) or {}
        cpu_prev = as_float(prior.get("cpu"))
        mem_prev = as_float(prior.get("memory"))
        cpu_delta = _delta(cpu_today, cpu_prev)
        mem_delta = _delta(mem_today, mem_prev)
        row["cpu_delta"] = cpu_delta
        row["memory_delta"] = mem_delta
        if cpu_delta is None and mem_delta is None:
            continue
        rows.append(
            {
                "device_id": device_id,
                "hostname": row.get("hostname") or "",
                "management_ip": row.get("management_ip") or "",
                "cpu": cpu_today,
                "cpu_previous": cpu_prev,
                "cpu_delta": cpu_delta,
                "memory": mem_today,
                "memory_previous": mem_prev,
                "memory_delta": mem_delta,
            }
        )
    rows.sort(key=lambda item: str(item.get("hostname") or ""))
    return rows


def apply_day_trends(
    analysis: dict[str, Any],
    *,
    day: date,
    root: Path,
) -> dict[str, Any]:
    """Mutate analysis with ``trend`` plus risk/inspected annotations.

    Reads ``reports/<yesterday>/analysis.json``. Missing or unreadable file
    writes ``trend.available=false`` and does not fail.
    """
    yesterday_iso = previous_date(day).isoformat()
    loaded = load_previous_analysis(day, root)
    if loaded is None:
        analysis["trend"] = empty_trend(yesterday_iso, available=False)
        return analysis

    yesterday_index = _index_risks(_as_list(loaded.get("risks")))
    today_risks = list(analysis.get("risks") or [])
    new_rows: list[dict[str, Any]] = []
    continuing_rows: list[dict[str, Any]] = []
    today_keys: set[RiskKey] = set()

    for row in today_risks:
        if not isinstance(row, dict):
            continue
        keys = risk_keys(row)
        if not keys:
            continue
        statuses: list[str] = []
        consecutive_values: list[int] = []
        per_port_days: dict[str, int] = {}
        for key in keys:
            today_keys.add(key)
            prior_row = yesterday_index.get(key)
            if prior_row is None:
                statuses.append(STATUS_NEW)
                consecutive_values.append(1)
                if key[2]:
                    per_port_days[key[2]] = 1
                new_rows.append(
                    _entry(row, status=STATUS_NEW, key=key, consecutive_days=1)
                )
            else:
                days = _consecutive_days(prior_row, key[2])
                statuses.append(STATUS_CONTINUING)
                consecutive_values.append(days)
                if key[2]:
                    per_port_days[key[2]] = days
                continuing_rows.append(
                    _entry(
                        row,
                        status=STATUS_CONTINUING,
                        key=key,
                        consecutive_days=days,
                    )
                )
        if per_port_days:
            row["port_consecutive_days"] = per_port_days
        if STATUS_CONTINUING in statuses:
            row["trend"] = STATUS_CONTINUING
            row["trend_label"] = STATUS_LABELS[STATUS_CONTINUING]
            row["consecutive_days"] = max(consecutive_values)
        else:
            row["trend"] = STATUS_NEW
            row["trend_label"] = STATUS_LABELS[STATUS_NEW]
            row["consecutive_days"] = 1

    resolved_rows: list[dict[str, Any]] = []
    for key, prior_row in yesterday_index.items():
        if key in today_keys:
            continue
        resolved_rows.append(
            _entry(prior_row, status=STATUS_RESOLVED, key=key, consecutive_days=None)
        )

    resources = _resource_rows(
        list(analysis.get("inspected") or []),
        _previous_metrics(loaded),
    )
    analysis["trend"] = {
        "available": True,
        "previous_date": loaded.get("date") or yesterday_iso,
        "new": _sort_trend_rows(new_rows),
        "continuing": _sort_trend_rows(continuing_rows),
        "resolved": _sort_trend_rows(resolved_rows),
        "counts": {
            "new": len(new_rows),
            "continuing": len(continuing_rows),
            "resolved": len(resolved_rows),
        },
        "resources": resources,
    }
    return analysis
