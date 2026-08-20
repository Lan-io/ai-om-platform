"""Build registration rows from inventory plus optional day data/backups.

Hostname / model rule: if that day's ``identity.json`` has a non-empty
``hostname`` or ``model``, it overrides the inventory value (device-reported
identity is preferred). Inspection columns stay 「无」 when the day has no
matching summary/meta.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from aion.inventory import load_inventory
from aion.paths import backups_device_file, data_day_dir, data_device_dir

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
    "备注",
)

_STATUS_KEEP = frozenset({"ok", "fail", "skipped"})
_NOTE_MAX = 80
_PROFILES = ("basic", "standard")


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
    notes: str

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


def _backup_label(
    *,
    device_id: str,
    day: date,
    root: Path,
    device_dir: Path,
) -> str:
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


def assemble_rows(
    inventory_path: Path,
    *,
    day: date,
    root: Path,
) -> list[RegistrationRow]:
    """One row per inventory device, in array order. Missing day data is allowed."""
    devices = load_inventory(inventory_path)
    day_dir = data_day_dir(day, root)
    day_present = day_dir.is_dir()
    summaries = {
        profile: _summary_by_id(day_dir, profile) if day_present else {}
        for profile in _PROFILES
    }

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
            device_id=device_id, day=day, root=root, device_dir=device_dir
        )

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
                notes="；".join(notes_parts),
            )
        )
    return rows
