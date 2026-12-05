"""Build registration rows from inventory plus optional day data/backups.

Hostname / model rule: if that day's ``identity.json`` has a non-empty
``hostname`` or ``model``, it overrides the inventory value (device-reported
identity is preferred). Inspection columns stay 「无」 when the day has no
matching summary/meta.

Health columns (CPU/内存/温度/电源/风险/异常摘要/解析提示) overlay day JSON
and, when present, ``reports/YYYY-MM-DD/analysis.json``. Risk grading is
reused from ``risk_engine`` (no second rule set). 「解析提示」只读
``analysis.json`` 的 ``parse_warnings``，不改扣分。「配置备份」优先读当日
``analysis.json`` ``inspected[].backup_status``（与日报四态一致）；无
analysis 时才回退旧有/无。变更短摘要不落全量 diff，不改扣分。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from aion.analysis.backup_continuity import STATUS_CHANGED, status_label
from aion.analysis.load_day import as_float, as_int
from aion.config import PROJECT_ROOT
from aion.inventory import load_inventory
from aion.thresholds import Thresholds, get_thresholds
from aion.paths import (
    backups_device_file,
    daily_analysis_file,
    data_day_dir,
    data_device_dir,
)

COLUMNS: tuple[str, ...] = (
    "设备ID",
    "主机名",
    "管理地址",
    "厂商",
    "型号",
    "角色",
    "站点/机房",
    "设备类型",
    "启用",
    "当日basic",
    "当日standard",
    "配置备份",
    "CPU%",
    "内存%",
    "温度℃",
    "电源",
    "风险",
    "异常摘要",
    "解析提示",
    "备注",
)

_STATUS_KEEP = frozenset({"ok", "fail", "skipped"})
_NOTE_MAX = 80
_ALERT_MAX = 80
_PROFILES = ("basic", "standard")
_EMPTY = "—"
_SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
_POWER_FAULT = ("fault", "error", "fail", "abnormal")


@dataclass(frozen=True)
class RegistrationRow:
    device_id: str
    hostname: str
    management_ip: str
    vendor: str
    model: str
    role: str
    site: str
    device_type: str
    enabled: str
    basic: str
    standard: str
    backup: str
    cpu: str
    memory: str
    temperature: str
    power: str
    risk: str
    alerts: str
    parse_warnings: str
    notes: str
    cpu_flag: str = ""
    mem_flag: str = ""
    temp_flag: bool = False
    power_flag: bool = False
    risk_flag: bool = False
    parse_flag: bool = False

    def as_tuple(self) -> tuple[str, ...]:
        return (
            self.device_id,
            self.hostname,
            self.management_ip,
            self.vendor,
            self.model,
            self.role,
            self.site,
            self.device_type,
            self.enabled,
            self.basic,
            self.standard,
            self.backup,
            self.cpu,
            self.memory,
            self.temperature,
            self.power,
            self.risk,
            self.alerts,
            self.parse_warnings,
            self.notes,
        )


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None


def _summary_by_id(day_dir: Path, profile: str) -> dict[str, dict[str, Any]]:
    data = _load_json(day_dir / f"summary_{profile}.json")
    if not isinstance(data, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in data.get("devices") or []:
        if not isinstance(row, dict):
            continue
        device_id = _text(row.get("device_id"))
        if device_id:
            out[device_id] = row
    return out


def _profile_status(
    device_id: str,
    summary: dict[str, dict[str, Any]],
    meta: Any,
) -> str:
    row = summary.get(device_id)
    if row is not None:
        status = _text(row.get("status"))
        if status in _STATUS_KEEP:
            return status
        if status == "not_attempted":
            return "无"
        if status:
            return status
    if isinstance(meta, dict) and "success" in meta:
        return "ok" if meta.get("success") is True else "fail"
    return "无"


def _fail_message(device_id: str, summary: dict[str, dict[str, Any]], meta: Any) -> str:
    row = summary.get(device_id)
    if row is not None:
        msg = _text(row.get("message"))
        if msg and msg.upper() != "OK":
            return msg
    if isinstance(meta, dict):
        err = _text(meta.get("error"))
        if err:
            return err
    return ""


def _clip(text: str, limit: int = _NOTE_MAX) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _fmt_number(value: float) -> str:
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.1f}"


def _pct_flag(value: float | None, warn_at: float, crit_at: float) -> str:
    if value is None:
        return ""
    if value >= crit_at:
        return "red"
    if value >= warn_at:
        return "yellow"
    return ""


def _index_inspected(rows: list[Any]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _text(row.get("device_id"))
        if device_id:
            by_id[device_id] = row
    return by_id


def _load_analysis_inspected(
    root: Path, day: date
) -> dict[str, dict[str, Any]] | None:
    """Per-device inspected[] from that day's analysis.json, if present."""
    data = _load_analysis_file(root, day)
    if data is None or "inspected" not in data:
        return None
    inspected = data.get("inspected")
    if not isinstance(inspected, list):
        return {}
    return _index_inspected(inspected)


def _backup_from_inspected(row: dict[str, Any]) -> str | None:
    status = _text(row.get("backup_status"))
    if not status:
        return None
    label = status_label(status)
    if status != STATUS_CHANGED:
        return label
    summary = _text(row.get("backup_change_summary"))
    if not summary:
        return label
    return _clip(f"{label} {summary}", _ALERT_MAX)


def _backup_label(
    *,
    device_id: str,
    day: date,
    root: Path,
    device_dir: Path,
    inspected: dict[str, dict[str, Any]] | None,
) -> str:
    if inspected is not None:
        row = inspected.get(device_id)
        if isinstance(row, dict):
            from_analysis = _backup_from_inspected(row)
            if from_analysis is not None:
                return from_analysis
    cfg = backups_device_file(device_id, day, root)
    on_disk = False
    try:
        on_disk = cfg.is_file() and cfg.stat().st_size > 0
    except OSError:
        on_disk = False
    backup = _load_json(device_dir / "config_backup.json")
    collected = isinstance(backup, dict) and backup.get("collected") is True
    if collected or on_disk:
        return "有"
    return "无"


def _cpu_mem(resources: Any, t: Thresholds) -> tuple[str, str, str, str]:
    if not isinstance(resources, dict):
        return _EMPTY, _EMPTY, "", ""
    cpu_raw = resources.get("cpu")
    mem_raw = resources.get("memory")
    cpu_map = cpu_raw if isinstance(cpu_raw, dict) else {}
    mem_map = mem_raw if isinstance(mem_raw, dict) else {}
    cpu = as_float(cpu_map.get("system_cpu_usage_percent"))
    mem = as_float(mem_map.get("memory_using_percent"))
    cpu_text = _fmt_number(cpu) if cpu is not None else _EMPTY
    mem_text = _fmt_number(mem) if mem is not None else _EMPTY
    return (
        cpu_text,
        mem_text,
        _pct_flag(cpu, t.cpu_p3_percent, t.cpu_p2_percent),
        _pct_flag(mem, t.mem_p3_percent, t.mem_p2_percent),
    )


def _temperature(environment: Any, t: Thresholds) -> tuple[str, bool]:
    if not isinstance(environment, dict):
        return _EMPTY, False
    temp = environment.get("temperature")
    if not isinstance(temp, dict):
        return _EMPTY, False
    max_c = as_float(temp.get("max_c"))
    abnormal = as_int(temp.get("abnormal")) or 0
    over = max_c is not None and max_c >= t.temp_abnormal_c
    hot = abnormal > 0 or over
    if max_c is None and not hot:
        return _EMPTY, False
    parts: list[str] = []
    if max_c is not None:
        parts.append(_fmt_number(max_c))
    if abnormal > 0:
        parts.append(f"异常{abnormal}")
    return " ".join(parts), hot


def _is_absent_psu(item: dict[str, Any]) -> bool:
    state = str(item.get("state") or item.get("status") or "").lower()
    online = str(item.get("online") or "").lower()
    return "absent" in state or online == "absent"


def _is_fault_psu(item: dict[str, Any]) -> bool:
    if _is_absent_psu(item):
        return False
    state = str(item.get("state") or item.get("status") or "").lower()
    return any(tok in state for tok in _POWER_FAULT)


def _power(environment: Any) -> tuple[str, bool]:
    if not isinstance(environment, dict):
        return _EMPTY, False
    power = environment.get("power")
    if not isinstance(power, dict):
        return _EMPTY, False
    items = [i for i in (power.get("items") or []) if isinstance(i, dict)]
    present = as_int(power.get("present"))
    if present is None:
        present = sum(1 for i in items if not _is_absent_psu(i))
    faults = sum(1 for i in items if _is_fault_psu(i))
    if faults:
        return f"异常{faults}", True
    if present > 0:
        return "正常", False
    return _EMPTY, False


def _index_risks(rows: list[Any]) -> dict[str, list[dict[str, Any]]]:
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _text(row.get("device_id"))
        if device_id:
            by_id.setdefault(device_id, []).append(row)
    return by_id


def _index_parse_warnings(rows: list[Any]) -> dict[str, list[dict[str, Any]]]:
    by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        device_id = _text(row.get("device_id"))
        if not device_id:
            continue
        by_id.setdefault(device_id, []).append(row)
    return by_id


def _load_analysis_file(root: Path, day: date) -> dict[str, Any] | None:
    data = _load_json(daily_analysis_file(day, root))
    return data if isinstance(data, dict) else None


def _load_analysis_parse_warnings(
    root: Path, day: date
) -> dict[str, list[dict[str, Any]]] | None:
    """Device-level parse_warnings from that day's analysis.json only."""
    data = _load_analysis_file(root, day)
    if data is None or "parse_warnings" not in data:
        return None
    warnings = data.get("parse_warnings")
    if not isinstance(warnings, list):
        return {}
    return _index_parse_warnings(warnings)


def _load_analysis_risks(root: Path, day: date) -> dict[str, list[dict[str, Any]]] | None:
    data = _load_analysis_file(root, day)
    if data is None or "risks" not in data:
        return None
    risks = data.get("risks")
    if not isinstance(risks, list):
        return None
    return _index_risks(risks)


def _fallback_risks(
    root: Path, day: date, thresholds: Thresholds
) -> dict[str, list[dict[str, Any]]] | None:
    from aion.analysis import DayLoadError, analyze_day, load_day

    try:
        # LAN-172: a split data root has no docs/; fall back to the program inventory.
        snapshot = load_day(day, root=root, program_root=PROJECT_ROOT)
        payload = analyze_day(snapshot, thresholds=thresholds)
    except DayLoadError:
        return None
    except (OSError, ValueError, TypeError):
        return None
    risks = payload.get("risks") if isinstance(payload, dict) else None
    if not isinstance(risks, list):
        return {}
    return _index_risks(risks)


def _risk_cells(
    device_id: str,
    *,
    inspected: bool,
    by_id: dict[str, list[dict[str, Any]]] | None,
) -> tuple[str, str, bool]:
    if by_id is None:
        return _EMPTY, "", False
    rows = by_id.get(device_id) or []
    if not rows:
        return ("无" if inspected else _EMPTY), "", False
    worst = min(
        rows,
        key=lambda r: _SEV_ORDER.get(str(r.get("severity") or ""), 9),
    )
    sev = str(worst.get("severity") or "")
    if sev not in _SEV_ORDER:
        sev = _EMPTY
    label = sev if len(rows) == 1 else f"{sev}（{len(rows)}）"
    titles: list[str] = []
    ordered = sorted(
        rows, key=lambda r: _SEV_ORDER.get(str(r.get("severity") or ""), 9)
    )
    for row in ordered:
        title = _text(row.get("problem"))
        if title:
            titles.append(title)
    return label, _clip("；".join(titles), _ALERT_MAX), sev in ("P0", "P1")


def _parse_warning_cell(
    device_id: str,
    by_id: dict[str, list[dict[str, Any]]] | None,
) -> tuple[str, bool]:
    if by_id is None:
        return "", False
    rows = by_id.get(device_id) or []
    if not rows:
        return "", False
    parts: list[str] = []
    for row in rows:
        message = _text(row.get("message")) or _text(row.get("code"))
        filename = _text(row.get("file"))
        if filename and message and filename not in message:
            parts.append(f"{filename}: {message}")
        elif message:
            parts.append(message)
    if not parts:
        return "", False
    return _clip("；".join(parts), _ALERT_MAX), True


def assemble_rows(
    inventory_path: Path,
    *,
    day: date,
    root: Path,
    settings: dict[str, Any] | None = None,
    thresholds: Thresholds | None = None,
) -> list[RegistrationRow]:
    """One row per inventory device, in array order. Missing day data is allowed."""
    t = thresholds if thresholds is not None else get_thresholds(settings)
    devices = load_inventory(inventory_path)
    day_dir = data_day_dir(day, root)
    day_present = day_dir.is_dir()
    summaries = {
        profile: _summary_by_id(day_dir, profile) if day_present else {}
        for profile in _PROFILES
    }
    risks_by_id = _load_analysis_risks(root, day)
    if risks_by_id is None and day_present:
        risks_by_id = _fallback_risks(root, day, t)
    warnings_by_id = _load_analysis_parse_warnings(root, day)
    inspected_by_id = _load_analysis_inspected(root, day)

    rows: list[RegistrationRow] = []
    for device in devices:
        device_id = _text(device.get("id"))
        device_dir = data_device_dir(device_id, day, root)
        identity = _load_json(device_dir / "identity.json")
        identity_map = identity if isinstance(identity, dict) else {}
        metas = {
            profile: _load_json(device_dir / f"meta_{profile}.json")
            for profile in _PROFILES
        }

        inv_hostname = _text(device.get("hostname"))
        id_hostname = _text(identity_map.get("hostname"))
        hostname = id_hostname or inv_hostname
        inv_model = _text(device.get("model"))
        id_model = _text(identity_map.get("model"))
        model = id_model or inv_model

        basic = _profile_status(device_id, summaries["basic"], metas["basic"])
        standard = _profile_status(
            device_id, summaries["standard"], metas["standard"]
        )
        backup = _backup_label(
            device_id=device_id,
            day=day,
            root=root,
            device_dir=device_dir,
            inspected=inspected_by_id,
        )
        inspected = (
            basic in ("ok", "fail")
            or standard in ("ok", "fail")
            or device_dir.is_dir()
        )

        cpu, memory, cpu_flag, mem_flag = _cpu_mem(
            _load_json(device_dir / "resources.json"), t
        )
        environment = _load_json(device_dir / "environment.json")
        temperature, temp_flag = _temperature(environment, t)
        power, power_flag = _power(environment)
        risk, alerts, risk_flag = _risk_cells(
            device_id, inspected=inspected, by_id=risks_by_id
        )
        parse_text, parse_flag = _parse_warning_cell(device_id, warnings_by_id)

        notes_parts: list[str] = []
        if device.get("enabled", True) is False:
            notes_parts.append("未启用")
        if id_hostname and id_hostname != inv_hostname:
            notes_parts.append("主机名取自当日 identity")
        if id_model and id_model != inv_model:
            notes_parts.append("型号取自当日 identity")
        if basic == "fail":
            fail = _fail_message(device_id, summaries["basic"], metas["basic"])
            if fail:
                notes_parts.append(f"basic: {_clip(fail)}")
        if standard == "fail":
            fail = _fail_message(device_id, summaries["standard"], metas["standard"])
            if fail:
                notes_parts.append(f"standard: {_clip(fail)}")
        inv_notes = _text(device.get("notes"))
        if inv_notes:
            notes_parts.append(_clip(inv_notes))

        rows.append(
            RegistrationRow(
                device_id=device_id,
                hostname=hostname,
                management_ip=_text(device.get("management_ip")),
                vendor=_text(device.get("vendor")),
                model=model,
                role=_text(device.get("role")),
                site=_text(device.get("site")),
                device_type=_text(device.get("device_type")),
                enabled="是" if device.get("enabled", True) else "否",
                basic=basic,
                standard=standard,
                backup=backup,
                cpu=cpu,
                memory=memory,
                temperature=temperature,
                power=power,
                risk=risk,
                alerts=alerts,
                parse_warnings=parse_text,
                notes="；".join(notes_parts),
                cpu_flag=cpu_flag,
                mem_flag=mem_flag,
                temp_flag=temp_flag,
                power_flag=power_flag,
                risk_flag=risk_flag,
                parse_flag=parse_flag,
            )
        )
    return rows
