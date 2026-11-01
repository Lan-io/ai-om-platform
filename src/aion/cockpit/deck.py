"""Cockpit read model (LAN-155): full-fidelity, read-only views of on-disk data.

Consumer side only. Reads data/<day>/<device>/*.json, data/<day>/summary_*.json,
reports/<day>/analysis.json and the inventory. Display status and risk level come
from ``read_model.assemble_day`` (the same rules the sqlite index records).

Never returns raw/ text, config backup bodies, SSH credential fields, or local
absolute paths. Does not collect, does not call a model, does not write files.
"""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from aion.cockpit.read_model import (
    assemble_day,
    assemble_history,
    clamp_history_days,
    load_analysis,
)
from aion.health import analysis_fleet_health
from aion.inventory import InventoryError, load_inventory
from aion.paths import (
    daily_analysis_file,
    daily_inspection_html_file,
    is_demo_root,
    read_demo_manifest,
    data_day_dir,
    data_device_dir,
    registration_xlsx_file,
    reports_day_dir,
)

_DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DEVICE_DIR_RE = re.compile(r"^[A-Za-z0-9_-]+$")

# Inventory keys safe to show. username / auth_method / ssh_key / ssh_port stay out.
_INVENTORY_KEYS = (
    "id",
    "hostname",
    "management_ip",
    "vendor",
    "model",
    "device_type",
    "role",
    "site",
    "enabled",
    "tags",
    "last_verified",
    "notes",
)
_DEVICE_FILES = (
    "identity",
    "clock",
    "resources",
    "stack",
    "environment",
    "interfaces",
    "alarms",
    "config_backup",
)
_COMMAND_KEYS = ("name", "command", "ok", "required", "bytes", "nonblank", "error")
_META_KEYS = (
    "profile",
    "collection_date",
    "started_at",
    "finished_at",
    "success",
    "error",
)
_SUMMARY_KEYS = (
    "profile",
    "mode",
    "order",
    "collection_date",
    "started_at",
    "finished_at",
    "fail_fast",
    "eligible_count",
    "attempted_count",
    "succeeded_count",
    "failed_count",
    "skipped_count",
    "not_attempted_count",
    "success",
)
_SUMMARY_DEVICE_KEYS = (
    "device_id",
    "hostname",
    "vendor",
    "management_ip",
    "status",
    "message",
)
_ANALYSIS_KEYS = (
    "date",
    "generated_at",
    "inventory_total",
    "inspected_count",
    "profiles",
    "healthy_devices",
    "healthy_rate",
    "risk_level",
    "counts",
    "charts",
    "backup_summary",
    "recommendations",
    "top_cpu",
    "top_memory",
    "trend",
    "clock_unreliable_note",
    "parse_warnings",
    "risks",
    "alarm_lines",
)
_UPTIME_UNITS = {
    "week": 7 * 24 * 60,
    "day": 24 * 60,
    "hour": 60,
    "minute": 1,
}
_UPTIME_RE = re.compile(r"(\d+)\s*(week|day|hour|minute)", re.IGNORECASE)
_TIME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}):(\d{2}):(\d{2})")
DEVICE_TREND_DEFAULT_DAYS = 30


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _obj(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _pick(source: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    data = _obj(source)
    return {key: data[key] for key in keys if key in data}


def _strip_paths(value: Any) -> Any:
    """Drop keys that carry local absolute paths or credential hints."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            text = str(key)
            if text.endswith("_path") or text.endswith("_dir") or text == "ssh_key":
                continue
            out[text] = _strip_paths(item)
        return out
    if isinstance(value, list):
        return [_strip_paths(item) for item in value]
    return value


def uptime_minutes(text: Any) -> int | None:
    """'62 weeks, 6 days, 3 hours' / '1611 days, 6 hours' → minutes. Unknown → None."""
    if not isinstance(text, str):
        return None
    total = 0
    found = False
    for amount, unit in _UPTIME_RE.findall(text):
        total += int(amount) * _UPTIME_UNITS[unit.lower()]
        found = True
    return total if found else None


def _seconds_between(start: Any, end: Any) -> int | None:
    if not isinstance(start, str) or not isinstance(end, str):
        return None
    a = _TIME_RE.search(start)
    b = _TIME_RE.search(end)
    if a is None or b is None:
        return None

    def _abs(m: re.Match[str]) -> int:
        y, mo, d = (int(x) for x in m.group(1).split("-"))
        days = date(y, mo, d).toordinal()
        return days * 86400 + int(m.group(2)) * 3600 + int(m.group(3)) * 60 + int(m.group(4))

    try:
        delta = _abs(b) - _abs(a)
    except ValueError:
        return None
    return delta if delta >= 0 else None


def load_inventory_full(
    root: Path, program_root: Path | None = None
) -> list[dict[str, Any]]:
    path = root / "docs" / "device-inventory.json"
    # A sanitized demo root never falls back to the program root's real inventory.
    if not path.is_file() and program_root is not None and not is_demo_root(root):
        alt = Path(program_root) / "docs" / "device-inventory.json"
        if alt.is_file():
            path = alt
    try:
        rows = load_inventory(path)
    except InventoryError:
        return []
    return [_pick(row, _INVENTORY_KEYS) for row in rows if row.get("id")]


# ---------------------------------------------------------------- day listing


def _date_dirs(base: Path) -> set[str]:
    if not base.is_dir():
        return set()
    out: set[str] = set()
    try:
        for child in base.iterdir():
            if child.is_dir() and _DAY_RE.fullmatch(child.name):
                out.add(child.name)
    except OSError:
        return set()
    return out


def list_available_days(root: Path) -> dict[str, Any]:
    """Every date that has data/ or reports/, newest first. Cheap: no JSON parse."""
    data_days = _date_dirs(root / "data")
    report_days = _date_dirs(root / "reports")
    manifest = read_demo_manifest(root) or {}
    raw_withheld = manifest.get("withheld_exports")
    withheld_map: dict[str, Any] = raw_withheld if isinstance(raw_withheld, dict) else {}
    rows: list[dict[str, Any]] = []
    for key in sorted(data_days | report_days, reverse=True):
        try:
            day = date.fromisoformat(key)
        except ValueError:
            continue
        device_count = 0
        if key in data_days:
            try:
                device_count = sum(
                    1
                    for child in data_day_dir(day, root).iterdir()
                    if child.is_dir() and _DEVICE_DIR_RE.fullmatch(child.name)
                )
            except OSError:
                device_count = 0
        rows.append(
            {
                "date": key,
                "data_present": key in data_days,
                "reports_present": key in report_days,
                "device_count": device_count,
                "has_analysis": daily_analysis_file(day, root).is_file(),
                "has_daily_inspection_html": daily_inspection_html_file(day, root).is_file(),
                "has_registration_xlsx": registration_xlsx_file(day, root).is_file(),
                "withheld_exports": sorted(
                    name
                    for name, listed in withheld_map.items()
                    if isinstance(listed, list) and key in listed
                ),
            }
        )
    latest = next((row["date"] for row in rows if row["has_analysis"]), None)
    if latest is None:
        latest = next((row["date"] for row in rows if row["data_present"]), None)
    return {"days": rows, "latest": latest, "dataset": dataset_info(root)}


def dataset_info(root: Path) -> dict[str, Any]:
    """Where the data comes from: the local collector, or a sanitized demo root."""
    manifest = read_demo_manifest(root)
    if manifest is None:
        return {"mode": "local", "sanitized": False}
    return {
        "mode": "demo",
        "sanitized": bool(manifest.get("sanitized", True)),
        "generated_at": manifest.get("generated_at"),
        "first_day": manifest.get("first_day"),
        "last_day": manifest.get("last_day"),
        "device_count": manifest.get("device_count"),
    }


# --------------------------------------------------------------- device files


def _device_files(root: Path, day: date, device_id: str) -> dict[str, Any]:
    base = data_device_dir(device_id, day, root)
    files: dict[str, Any] = {}
    for name in _DEVICE_FILES:
        files[name] = _load_json(base / f"{name}.json")
    files["meta_basic"] = _load_json(base / "meta_basic.json")
    standard = _load_json(base / "meta_standard.json")
    if standard is None:
        legacy = _obj(_load_json(base / "meta.json"))
        if legacy.get("profile") == "standard":
            standard = legacy
    files["meta_standard"] = standard
    files["present"] = base.is_dir()
    return files


def _state_histogram(items: list[Any], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in items:
        value = _obj(item).get(key)
        label = str(value).strip() if value not in (None, "") else "—"
        out[label] = out.get(label, 0) + 1
    return out


def _temperature_summary(temp: dict[str, Any]) -> dict[str, Any]:
    items = _list(temp.get("items"))
    hottest: dict[str, Any] | None = None
    best_ratio = -1.0
    for item in items:
        row = _obj(item)
        current = _num(row.get("current_c"))
        upper = _num(row.get("upper_c"))
        if current is None or upper is None or upper <= 0:
            continue
        ratio = current / upper
        if ratio > best_ratio:
            best_ratio = ratio
            hottest = row
    return {
        "count": _int(temp.get("count")),
        "abnormal": _int(temp.get("abnormal")),
        "max_c": _num(temp.get("max_c")),
        "headroom_ratio": round(best_ratio, 3) if hottest is not None else None,
        "hottest": _pick(hottest, ("chassis", "slot", "sensor", "current_c", "upper_c"))
        if hottest is not None
        else None,
    }


def _command_stats(meta: Any) -> dict[str, Any] | None:
    data = _obj(meta)
    if not data:
        return None
    commands = [_obj(c) for c in _list(data.get("commands"))]
    ok = sum(1 for c in commands if c.get("ok") is True)
    total_bytes = sum(_int(c.get("bytes")) or 0 for c in commands)
    return {
        "success": data.get("success"),
        "error": data.get("error"),
        "started_at": data.get("started_at"),
        "finished_at": data.get("finished_at"),
        "duration_s": _seconds_between(data.get("started_at"), data.get("finished_at")),
        "commands_ok": ok,
        "commands_total": len(commands),
        "bytes": total_bytes,
    }


def _meta_detail(meta: Any) -> dict[str, Any] | None:
    data = _obj(meta)
    if not data:
        return None
    out = _pick(data, _META_KEYS)
    out["duration_s"] = _seconds_between(data.get("started_at"), data.get("finished_at"))
    out["commands"] = [_pick(c, _COMMAND_KEYS) for c in _list(data.get("commands"))]
    return out


def _card(
    device_id: str,
    files: dict[str, Any],
    inventory_row: dict[str, Any] | None,
    day_item: dict[str, Any] | None,
) -> dict[str, Any]:
    inv = inventory_row or {}
    item = day_item or {}
    identity = _obj(files.get("identity"))
    resources = _obj(files.get("resources"))
    cpu = _obj(resources.get("cpu"))
    memory = _obj(resources.get("memory"))
    env = _obj(files.get("environment"))
    power = _obj(env.get("power"))
    fans = _obj(env.get("fans"))
    temp = _obj(env.get("temperature"))
    iface = _obj(files.get("interfaces"))
    alarms = _obj(files.get("alarms"))
    clock = _obj(files.get("clock"))
    backup = _obj(files.get("config_backup"))
    stack = _obj(files.get("stack"))
    risks = [_obj(r) for r in _list(item.get("risks"))]
    cpu_value = _num(item.get("cpu_percent"))
    if cpu_value is None:
        cpu_value = _num(cpu.get("system_cpu_usage_percent"))
    mem_value = _num(item.get("memory_percent"))
    if mem_value is None:
        mem_value = _num(memory.get("memory_using_percent"))
    return {
        "device_id": device_id,
        "hostname": item.get("hostname") or inv.get("hostname") or identity.get("hostname"),
        "management_ip": item.get("management_ip") or inv.get("management_ip"),
        "vendor": item.get("vendor") or inv.get("vendor"),
        "model": inv.get("model"),
        "model_full": identity.get("model"),
        "device_type": inv.get("device_type"),
        "role": item.get("role") or inv.get("role"),
        "site": inv.get("site"),
        "tags": _list(inv.get("tags")),
        "enabled": inv.get("enabled"),
        "data_present": bool(files.get("present")),
        "status": item.get("status") or "no_data",
        "risk_level": item.get("risk_level"),
        "device_score": _int(item.get("device_score")),
        "basic_status": item.get("basic_status"),
        "standard_status": item.get("standard_status"),
        "parse_warning": bool(item.get("parse_warning")),
        "risk_count": len(risks),
        "risk_codes": sorted({str(r.get("code")) for r in risks if r.get("code")}),
        "software_version": identity.get("software_version"),
        "uptime": identity.get("uptime"),
        "uptime_minutes": uptime_minutes(identity.get("uptime")),
        "cpu": cpu_value,
        "memory": mem_value,
        "cpu_delta": _num(item.get("cpu_delta")),
        "memory_delta": _num(item.get("memory_delta")),
        "temperature": _temperature_summary(temp) if temp else None,
        "power": {
            "count": _int(power.get("count")),
            "present": _int(power.get("present")),
            "supplying": _int(power.get("supplying")),
            "states": _state_histogram(_list(power.get("items")), "state"),
        }
        if power
        else None,
        "fans": {
            "count": _int(fans.get("count")),
            "present": _int(fans.get("present")),
            "states": _state_histogram(_list(fans.get("items")), "state"),
        }
        if fans
        else None,
        "interfaces": _pick(
            iface,
            ("total", "up", "down", "admin_down", "other", "error_in_sum", "error_out_sum"),
        )
        if iface
        else None,
        "alarms": {
            "active_count": _int(alarms.get("active_count")),
            "max_severity": alarms.get("max_severity"),
            "trap_count": _int(alarms.get("trap_count")),
            "log_count": _int(alarms.get("log_count")),
            "log_24h": _int(alarms.get("recent_log_last_24h_count")),
            "outcome": alarms.get("alarm_outcome"),
        }
        if alarms
        else None,
        "ntp_synchronized": clock.get("ntp_synchronized") if clock else None,
        "ntp_status": item.get("ntp_status"),
        "clock_unreliable": item.get("clock_unreliable"),
        "backup": {
            "collected": backup.get("collected"),
            "bytes": _int(backup.get("bytes")),
            "status": item.get("backup_status"),
            "label": item.get("backup_status_label"),
            "change_summary": item.get("backup_change_summary"),
            "previous_date": item.get("backup_previous_date"),
        },
        "stack": {
            "type": stack.get("stack_type"),
            "members": len(_list(stack.get("members"))),
        }
        if stack
        else None,
        "collect": {
            "basic": _command_stats(files.get("meta_basic")),
            "standard": _command_stats(files.get("meta_standard")),
        },
    }


def _summary_detail(root: Path, day: date, profile: str) -> dict[str, Any] | None:
    data = _obj(_load_json(data_day_dir(day, root) / f"summary_{profile}.json"))
    if not data:
        return None
    out = _pick(data, _SUMMARY_KEYS)
    out["duration_s"] = _seconds_between(data.get("started_at"), data.get("finished_at"))
    out["devices"] = [_pick(d, _SUMMARY_DEVICE_KEYS) for d in _list(data.get("devices"))]
    return out


def _with_fleet_health(analysis: dict[str, Any]) -> dict[str, Any]:
    """Healthy-device fields; derived for analysis.json written before LAN-159."""
    healthy, rate = analysis_fleet_health(analysis)
    return {"healthy_devices": healthy, "healthy_rate": rate}


def _analysis_view(analysis: dict[str, Any] | None) -> dict[str, Any] | None:
    if analysis is None:
        return None
    view = _pick(analysis, _ANALYSIS_KEYS)
    view.update(_with_fleet_health(analysis))
    return _strip_paths(view)


def assemble_fleet(
    root: Path, day: date, *, program_root: Path | None = None
) -> dict[str, Any]:
    """Whole-fleet snapshot for one day: summary, analysis, batch runs, device cards."""
    summary = assemble_day(root, day, program_root=program_root, load_details=True)
    inventory = load_inventory_full(root, program_root=program_root)
    inv_by_id = {str(row["id"]): row for row in inventory}
    analysis = load_analysis(root, day)
    cards: list[dict[str, Any]] = []
    for device in summary.devices:
        item = device.to_dict()
        files = _device_files(root, day, device.device_id)
        cards.append(_card(device.device_id, files, inv_by_id.get(device.device_id), item))
    return {
        "date": day.isoformat(),
        "day": summary.to_dict(include_devices=False),
        "analysis": _analysis_view(analysis),
        "runs": {
            "basic": _summary_detail(root, day, "basic"),
            "standard": _summary_detail(root, day, "standard"),
        },
        "devices": cards,
    }


def _device_analysis(analysis: dict[str, Any] | None, device_id: str) -> dict[str, Any]:
    if analysis is None:
        return {"present": False}

    def _rows(value: Any) -> list[dict[str, Any]]:
        return [
            _obj(r) for r in _list(value) if _obj(r).get("device_id") == device_id
        ]

    inspected = next(iter(_rows(analysis.get("inspected"))), None)
    trend = _obj(analysis.get("trend"))
    hostname = (inspected or {}).get("hostname")
    # Recommendations read "<hostname>（<ip>）：…". Match the full name, so
    # "SW-1" does not pick up the rows of "SW-10".
    prefix = f"{hostname}（" if hostname else None
    recs = [
        str(r)
        for r in _list(analysis.get("recommendations"))
        if prefix and isinstance(r, str) and r.startswith(prefix)
    ]
    top_cpu = [_obj(r) for r in _list(analysis.get("top_cpu"))]
    top_mem = [_obj(r) for r in _list(analysis.get("top_memory"))]
    cpu_rank = next(
        (i + 1 for i, r in enumerate(top_cpu) if r.get("device_id") == device_id), None
    )
    mem_rank = next(
        (i + 1 for i, r in enumerate(top_mem) if r.get("device_id") == device_id), None
    )
    resources = next(iter(_rows(trend.get("resources"))), None)
    return {
        "present": True,
        "generated_at": analysis.get("generated_at"),
        "inspected": inspected,
        "risks": _rows(analysis.get("risks")),
        "alarm_lines": _rows(analysis.get("alarm_lines")),
        "parse_warnings": _rows(analysis.get("parse_warnings")),
        "trend": {
            "available": trend.get("available"),
            "previous_date": trend.get("previous_date"),
            "new": _rows(trend.get("new")),
            "continuing": _rows(trend.get("continuing")),
            "resolved": _rows(trend.get("resolved")),
            "resources": resources,
        },
        "recommendations": recs,
        "cpu_rank": cpu_rank,
        "memory_rank": mem_rank,
    }


def assemble_device_dossier(
    root: Path, day: date, device_id: str, *, program_root: Path | None = None
) -> dict[str, Any] | None:
    """Everything known about one device on one day. Unknown device → None."""
    summary = assemble_day(root, day, program_root=program_root, load_details=True)
    found = next((d for d in summary.devices if d.device_id == device_id), None)
    if found is None:
        return None
    inventory = load_inventory_full(root, program_root=program_root)
    inv_row = next((row for row in inventory if row.get("id") == device_id), None)
    files = _device_files(root, day, device_id)
    item = found.to_dict()
    card = _card(device_id, files, inv_row, item)
    env = _obj(files.get("environment"))
    alarms = _obj(files.get("alarms"))
    events = _list(alarms.get("recent_log_events")) or _list(alarms.get("recent_log_sample"))
    iface = _obj(files.get("interfaces"))
    return {
        "date": day.isoformat(),
        "card": card,
        "inventory": inv_row,
        "day_item": item,
        "identity": _strip_paths(files.get("identity")),
        "clock": _strip_paths(files.get("clock")),
        "resources": _strip_paths(files.get("resources")),
        "stack": _strip_paths(files.get("stack")),
        "environment": {
            "power": _strip_paths(env.get("power")),
            "fans": _strip_paths(env.get("fans")),
            "temperature": _strip_paths(env.get("temperature")),
            "inputs": env.get("inputs"),
        }
        if env
        else None,
        "interfaces": {
            "totals": card.get("interfaces"),
            "sample": [
                _pick(row, ("name", "state", "line"))
                for row in _list(iface.get("interfaces_sample"))
            ],
        }
        if iface
        else None,
        "alarms": {
            "active_count": _int(alarms.get("active_count")),
            "max_severity": alarms.get("max_severity"),
            "active_sample": [str(x) for x in _list(alarms.get("active_sample"))],
            "trap_count": _int(alarms.get("trap_count")),
            "log_count": _int(alarms.get("log_count")),
            "recent_log_count": _int(alarms.get("recent_log_count")),
            "recent_log_last_24h_count": _int(alarms.get("recent_log_last_24h_count")),
            "time_filter": alarms.get("time_filter"),
            "outcome": alarms.get("alarm_outcome"),
            "events": [str(x) for x in events],
            "inputs": alarms.get("inputs"),
        }
        if alarms
        else None,
        "config_backup": {
            "collected": _obj(files.get("config_backup")).get("collected"),
            "bytes": _int(_obj(files.get("config_backup")).get("bytes")),
        }
        if files.get("config_backup") is not None
        else None,
        "commands": {
            "basic": _meta_detail(files.get("meta_basic")),
            "standard": _meta_detail(files.get("meta_standard")),
        },
        "analysis": _device_analysis(load_analysis(root, day), device_id),
    }


# -------------------------------------------------------------------- history


def _span(end: date, days: int) -> list[date]:
    count = clamp_history_days(days)
    return [end - timedelta(days=count - 1 - i) for i in range(count)]


def assemble_device_trend(
    root: Path,
    device_id: str,
    end: date,
    days: int,
    *,
    program_root: Path | None = None,
) -> dict[str, Any] | None:
    """Per-day measurements for one device. Missing days stay as null points."""
    inventory = load_inventory_full(root, program_root=program_root)
    known = any(row.get("id") == device_id for row in inventory)
    points: list[dict[str, Any]] = []
    for day in _span(end, days):
        base = data_device_dir(device_id, day, root)
        present = base.is_dir()
        if present:
            known = True
        resources = _obj(_load_json(base / "resources.json")) if present else {}
        env = _obj(_load_json(base / "environment.json")) if present else {}
        iface = _obj(_load_json(base / "interfaces.json")) if present else {}
        alarms = _obj(_load_json(base / "alarms.json")) if present else {}
        backup = _obj(_load_json(base / "config_backup.json")) if present else {}
        temp = _obj(env.get("temperature"))
        points.append(
            {
                "date": day.isoformat(),
                "present": present,
                "cpu": _num(_obj(resources.get("cpu")).get("system_cpu_usage_percent")),
                "memory": _num(_obj(resources.get("memory")).get("memory_using_percent")),
                "temp_max": _num(temp.get("max_c")),
                "if_up": _int(iface.get("up")),
                "if_down": _int(iface.get("down")),
                "if_total": _int(iface.get("total")),
                "alarms_active": _int(alarms.get("active_count")),
                "logs_24h": _int(alarms.get("recent_log_last_24h_count")),
                "backup_bytes": _int(backup.get("bytes")),
            }
        )
    if not known:
        return None
    history = assemble_history(root, end, days, program_root=program_root)
    cells = next(
        (row.get("cells", []) for row in history["devices"] if row["device_id"] == device_id),
        [],
    )
    by_date = {cell.get("date"): cell for cell in cells}
    for point in points:
        cell = by_date.get(point["date"], {})
        point["status"] = cell.get("status")
        point["risk_level"] = cell.get("risk_level")
        point["device_score"] = cell.get("device_score")
    return {"device_id": device_id, "end": end.isoformat(), "points": points}


def assemble_timeline(
    root: Path, end: date, days: int, *, program_root: Path | None = None
) -> dict[str, Any]:
    """Fleet per-day series from analysis.json + v1 status matrix."""
    series: list[dict[str, Any]] = []
    for day in _span(end, days):
        analysis = load_analysis(root, day)
        point: dict[str, Any] = {
            "date": day.isoformat(),
            "data_present": data_day_dir(day, root).is_dir(),
            "reports_present": reports_day_dir(day, root).is_dir(),
            "has_analysis": analysis is not None,
        }
        if analysis is not None:
            charts = _obj(analysis.get("charts"))
            severity = {
                str(_obj(r).get("key")): _int(_obj(r).get("value"))
                for r in _list(charts.get("severity"))
            }
            trend = _obj(analysis.get("trend"))
            profiles = _obj(analysis.get("profiles"))
            point.update(
                {
                    **_with_fleet_health(analysis),
                    "risk_level": analysis.get("risk_level"),
                    "inspected": _int(analysis.get("inspected_count")),
                    "counts": _obj(analysis.get("counts")),
                    "severity": severity,
                    "risk_rows": len(_list(analysis.get("risks"))),
                    "alarm_lines": len(_list(analysis.get("alarm_lines"))),
                    "trend_counts": _obj(trend.get("counts")),
                    "runs": {
                        name: {
                            "succeeded": _int(_obj(profiles.get(name)).get("succeeded")),
                            "failed": _int(_obj(profiles.get(name)).get("failed")),
                            "duration_s": _seconds_between(
                                _obj(profiles.get(name)).get("started_at"),
                                _obj(profiles.get(name)).get("finished_at"),
                            ),
                        }
                        for name in ("basic", "standard")
                    },
                }
            )
        series.append(point)
    matrix = assemble_history(root, end, days, program_root=program_root)
    return {"end": end.isoformat(), "series": series, "matrix": matrix}
