"""Load one data/YYYY-MM-DD directory plus inventory into normalized records."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from aion.paths import backups_device_file, data_day_dir

PROFILES = ("basic", "standard")


class DayLoadError(Exception):
    """data/YYYY-MM-DD is missing or unreadable (CLI maps to exit 2)."""


@dataclass
class ProfileBatch:
    present: bool = False
    source: str = ""
    eligible: int | None = None
    succeeded: int | None = None
    failed: int | None = None
    skipped: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    devices: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DeviceRecord:
    """One device after merging inventory, summaries, and per-device JSON."""

    device_id: str
    hostname: str = ""
    management_ip: str = ""
    vendor: str = ""
    role: str = ""
    tags: list[str] = field(default_factory=list)
    site: str = ""
    device_type: str = ""
    in_inventory: bool = False
    has_data_dir: bool = False
    # True if any profile listed this device as ok or fail (attempted).
    attempted: bool = False
    statuses: dict[str, str | None] = field(default_factory=dict)
    fail_messages: dict[str, str] = field(default_factory=dict)
    cpu_percent: float | None = None
    memory_percent: float | None = None
    alarm_active_count: int | None = None
    alarm_samples: list[str] = field(default_factory=list)
    recent_logs: list[str] = field(default_factory=list)
    alarm_max_severity: str | None = None
    ntp_synchronized: bool | None = None
    ntp_detail: str | None = None
    temperature_abnormal: int | None = None
    temperature_max_c: float | None = None
    # None = no config_backup.json; True/False from collected.
    backup_collected: bool | None = None
    # Non-empty backups/YYYY-MM-DD/<id>.cfg for the same day.
    backup_on_disk: bool = False
    # collected=true OR on-disk cfg. Used for missing-backup risk.
    backup_present: bool = False
    # Judge backup only when the device was attempted or has a data dir.
    backup_applicable: bool = False


@dataclass
class DaySnapshot:
    day: date
    root: Path
    day_dir: Path
    inventory: list[dict[str, Any]]
    inventory_by_id: dict[str, dict[str, Any]]
    profiles: dict[str, ProfileBatch]
    devices: list[DeviceRecord]


def _load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _first_text(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _as_tags(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _load_inventory(root: Path) -> list[dict[str, Any]]:
    path = root / "docs" / "device-inventory.json"
    data = _load_json(path)
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict) and row.get("id")]


def _load_profile_batch(day_dir: Path, profile: str) -> ProfileBatch:
    named = day_dir / f"summary_{profile}.json"
    data = _load_json(named)
    source = named.name
    if not isinstance(data, dict):
        compat = _load_json(day_dir / "summary.json")
        if isinstance(compat, dict) and compat.get("profile") == profile:
            data = compat
            source = "summary.json"
        else:
            return ProfileBatch(present=False)
    devices = [row for row in (data.get("devices") or []) if isinstance(row, dict)]
    return ProfileBatch(
        present=True,
        source=source,
        eligible=as_int(data.get("eligible_count")),
        succeeded=as_int(data.get("succeeded_count")),
        failed=as_int(data.get("failed_count")),
        skipped=as_int(data.get("skipped_count")),
        started_at=data.get("started_at"),
        finished_at=data.get("finished_at"),
        devices=devices,
    )


def _device_dirs(day_dir: Path) -> list[Path]:
    return sorted(
        (p for p in day_dir.iterdir() if p.is_dir() and not p.name.startswith(".")),
        key=lambda p: p.name,
    )


def _ordered_ids(
    inventory: list[dict[str, Any]],
    profiles: dict[str, ProfileBatch],
    device_dirs: list[Path],
) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()

    def add(device_id: Any) -> None:
        text = str(device_id or "").strip()
        if not text or text in seen:
            return
        seen.add(text)
        ids.append(text)

    for row in inventory:
        add(row.get("id"))
    for profile in PROFILES:
        for row in profiles[profile].devices:
            add(row.get("device_id"))
    for path in device_dirs:
        add(path.name)
    return ids


def _summary_row(
    profiles: dict[str, ProfileBatch], device_id: str, profile: str
) -> dict[str, Any] | None:
    for row in profiles[profile].devices:
        if str(row.get("device_id") or "") == device_id:
            return row
    return None


def _cfg_on_disk(root: Path, day: date, device_id: str) -> bool:
    path = backups_device_file(device_id, day, root)
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _build_device(
    device_id: str,
    *,
    day: date,
    root: Path,
    day_dir: Path,
    inventory_by_id: dict[str, dict[str, Any]],
    profiles: dict[str, ProfileBatch],
) -> DeviceRecord:
    inv = inventory_by_id.get(device_id, {})
    device_dir = day_dir / device_id
    has_dir = device_dir.is_dir()
    identity = _load_json(device_dir / "identity.json") if has_dir else None
    meta_basic = _load_json(device_dir / "meta_basic.json") if has_dir else None
    meta_std = _load_json(device_dir / "meta_standard.json") if has_dir else None
    identity_map = identity if isinstance(identity, dict) else {}
    meta = meta_basic if isinstance(meta_basic, dict) else {}
    if not meta and isinstance(meta_std, dict):
        meta = meta_std

    statuses: dict[str, str | None] = {}
    fail_messages: dict[str, str] = {}
    attempted = False
    for profile in PROFILES:
        row = _summary_row(profiles, device_id, profile)
        status = str(row.get("status") or "").strip() if row else ""
        statuses[profile] = status or None
        if status in ("ok", "fail"):
            attempted = True
        if row is not None and status == "fail":
            fail_messages[profile] = str(row.get("message") or "").strip()

    summary_host = ""
    summary_vendor = ""
    summary_ip = ""
    for profile in PROFILES:
        row = _summary_row(profiles, device_id, profile)
        if not row:
            continue
        summary_host = summary_host or _first_text(row.get("hostname"))
        summary_vendor = summary_vendor or _first_text(row.get("vendor"))
        summary_ip = summary_ip or _first_text(row.get("management_ip"))

    rec = DeviceRecord(
        device_id=device_id,
        hostname=_first_text(
            identity_map.get("hostname"),
            meta.get("hostname"),
            inv.get("hostname"),
            summary_host,
            device_id,
        ),
        management_ip=_first_text(inv.get("management_ip"), summary_ip, meta.get("management_ip")),
        vendor=_first_text(meta.get("vendor"), inv.get("vendor"), summary_vendor),
        role=_first_text(inv.get("role")),
        tags=_as_tags(inv.get("tags")),
        site=_first_text(inv.get("site")),
        device_type=_first_text(inv.get("device_type")),
        in_inventory=bool(inv),
        has_data_dir=has_dir,
        attempted=attempted,
        statuses=statuses,
        fail_messages=fail_messages,
        backup_applicable=has_dir or attempted,
        backup_on_disk=_cfg_on_disk(root, day, device_id),
    )
    rec.backup_present = rec.backup_collected is True or rec.backup_on_disk

    if not has_dir:
        if rec.backup_applicable and not rec.backup_present:
            rec.backup_collected = False
        rec.backup_present = rec.backup_collected is True or rec.backup_on_disk
        return rec

    resources = _load_json(device_dir / "resources.json")
    if isinstance(resources, dict):
        cpu_raw = resources.get("cpu")
        mem_raw = resources.get("memory")
        cpu: dict[str, Any] = cpu_raw if isinstance(cpu_raw, dict) else {}
        mem: dict[str, Any] = mem_raw if isinstance(mem_raw, dict) else {}
        rec.cpu_percent = as_float(cpu.get("system_cpu_usage_percent"))
        rec.memory_percent = as_float(mem.get("memory_using_percent"))

    alarms = _load_json(device_dir / "alarms.json")
    if isinstance(alarms, dict):
        rec.alarm_active_count = as_int(alarms.get("active_count"))
        samples = alarms.get("active_sample") or []
        if isinstance(samples, list):
            rec.alarm_samples = [str(s) for s in samples if str(s).strip()]
        logs = alarms.get("recent_log_sample") or []
        if isinstance(logs, list):
            rec.recent_logs = [str(s) for s in logs if str(s).strip()]
        max_sev = alarms.get("max_severity")
        rec.alarm_max_severity = str(max_sev).strip() if max_sev else None

    clock = _load_json(device_dir / "clock.json")
    if isinstance(clock, dict):
        if isinstance(clock.get("ntp_synchronized"), bool):
            rec.ntp_synchronized = clock["ntp_synchronized"]
        rec.ntp_detail = _first_text(clock.get("ntp_detail")) or None

    environment = _load_json(device_dir / "environment.json")
    if isinstance(environment, dict):
        temperature = environment.get("temperature")
        if isinstance(temperature, dict):
            rec.temperature_abnormal = as_int(temperature.get("abnormal"))
            rec.temperature_max_c = as_float(temperature.get("max_c"))

    backup = _load_json(device_dir / "config_backup.json")
    if isinstance(backup, dict):
        rec.backup_collected = backup.get("collected") is True
    elif rec.backup_applicable and not rec.backup_on_disk:
        rec.backup_collected = False
    rec.backup_present = rec.backup_collected is True or rec.backup_on_disk

    return rec


def load_day(day: date, *, root: Path) -> DaySnapshot:
    """Read inventory + data/YYYY-MM-DD. Raises DayLoadError if the day dir is missing."""
    day_dir = data_day_dir(day, root)
    if not day_dir.is_dir():
        raise DayLoadError(f"data directory does not exist: {day_dir}")
    inventory = _load_inventory(root)
    inventory_by_id = {str(row["id"]): row for row in inventory}
    profiles = {profile: _load_profile_batch(day_dir, profile) for profile in PROFILES}
    dirs = _device_dirs(day_dir)
    devices = [
        _build_device(
            device_id,
            day=day,
            root=root,
            day_dir=day_dir,
            inventory_by_id=inventory_by_id,
            profiles=profiles,
        )
        for device_id in _ordered_ids(inventory, profiles, dirs)
    ]
    return DaySnapshot(
        day=day,
        root=root,
        day_dir=day_dir,
        inventory=inventory,
        inventory_by_id=inventory_by_id,
        profiles=profiles,
        devices=devices,
    )
