"""Config-backup month calendar and single-file download (LAN-170).

Read-only. The calendar never opens a ``.cfg`` body: change status comes from the
daily ``analysis.json`` (``inspected[].backup_status``, via the sqlite index when it
is current) and, on days without an analysis, from byte counts (``.cfg`` size on disk
or ``config_backup.json`` ``bytes``). ``open_backup_file`` is the one place that reads
a ``.cfg``, and only to return it unchanged for ``/export/backup/<day>/<id>.cfg``.
"""

from __future__ import annotations

import calendar
import json
import os
import re
import sqlite3
import stat
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from aion.analysis.backup_continuity import redact_change_summary
from aion.cockpit.deck import dataset_info, load_inventory_full
from aion.cockpit.index import is_valid_analysis
from aion.cockpit.queries import get_schema_version, open_index_readonly
from aion.paths import (
    backups_device_file,
    cockpit_index_file,
    daily_analysis_file,
    is_demo_root,
)

MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

STATUS_CHANGED = "changed"
STATUS_UNCHANGED = "unchanged"
STATUS_FIRST = "first"
STATUS_MISSING = "missing"
STATUS_NONE = "none"

# analysis.json backup_status -> calendar status.
_ANALYSIS_STATUS = {
    "changed": STATUS_CHANGED,
    "unchanged": STATUS_UNCHANGED,
    "present": STATUS_FIRST,
    "missing_today": STATUS_MISSING,
}
_DEVICE_KEYS = (
    "hostname",
    "management_ip",
    "vendor",
    "model",
    "device_type",
    "role",
    "site",
)


def parse_month(raw: str) -> date | None:
    """``YYYY-MM`` -> first day of that month, else None."""
    match = MONTH_RE.fullmatch(raw)
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), 1)
    except ValueError:  # year 0000
        return None


def default_month(root: Path, today: date) -> date:
    """Month of the latest inspected day (analysis first, then data); else today.

    Same rule as ``list_available_days()["latest"]`` without its per-day stats:
    newest-first over the date folders, stopping at the first hit.
    """
    def first_day(names: list[str]) -> date | None:
        for name in sorted(names, reverse=True):
            try:
                return date.fromisoformat(name)
            except ValueError:
                continue
        return None

    analysed = [
        d for d in _date_dir_names(root / "reports")
        if (root / "reports" / d / "analysis.json").is_file()
    ]
    latest = first_day(analysed) or first_day(_date_dir_names(root / "data"))
    return (latest or today).replace(day=1)


def _month_days(first: date) -> list[date]:
    last = calendar.monthrange(first.year, first.month)[1]
    return [first.replace(day=n) for n in range(1, last + 1)]


def _date_dir_names(base: Path) -> list[str]:
    try:
        with os.scandir(base) as entries:
            return [
                e.name
                for e in entries
                if DAY_RE.fullmatch(e.name) and e.is_dir(follow_symlinks=False)
            ]
    except OSError:
        return []


def _load_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


@dataclass
class _Source:
    """Per-request caches over one data root. Every reader is lazy."""

    root: Path
    demo: bool
    _cfg_sizes: dict[str, dict[str, int]] = field(default_factory=dict)
    _data_dirs: dict[str, set[str]] = field(default_factory=dict)
    _backup_json: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def cfg_sizes(self, day: str) -> dict[str, int]:
        """Non-empty regular ``<id>.cfg`` files of one backup day -> size. No body read."""
        cached = self._cfg_sizes.get(day)
        if cached is not None:
            return cached
        sizes: dict[str, int] = {}
        if not self.demo:
            try:
                with os.scandir(self.root / "backups" / day) as entries:
                    for entry in entries:
                        name = entry.name
                        if not name.endswith(".cfg"):
                            continue
                        device_id = name[:-4]
                        if not DEVICE_ID_RE.fullmatch(device_id):
                            continue
                        try:
                            st = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        if stat.S_ISREG(st.st_mode) and st.st_size > 0:
                            sizes[device_id] = st.st_size
            except OSError:
                pass
        self._cfg_sizes[day] = sizes
        return sizes

    def data_dirs(self, day: str) -> set[str]:
        cached = self._data_dirs.get(day)
        if cached is not None:
            return cached
        found: set[str] = set()
        try:
            with os.scandir(self.root / "data" / day) as entries:
                for entry in entries:
                    if DEVICE_ID_RE.fullmatch(entry.name) and entry.is_dir(
                        follow_symlinks=False
                    ):
                        found.add(entry.name)
        except OSError:
            pass
        self._data_dirs[day] = found
        return found

    def backup_json(self, day: str, device_id: str) -> dict[str, Any]:
        key = (day, device_id)
        cached = self._backup_json.get(key)
        if cached is not None:
            return cached
        payload: dict[str, Any] = {}
        if device_id in self.data_dirs(day):
            raw = _load_json(self.root / "data" / day / device_id / "config_backup.json")
            if isinstance(raw, dict):
                payload = raw
        self._backup_json[key] = payload
        return payload

    def size(self, day: str, device_id: str) -> int | None:
        """Backup size of one day: ``.cfg`` on disk first, then the collector's byte count."""
        on_disk = self.cfg_sizes(day).get(device_id)
        if on_disk is not None:
            return on_disk
        info = self.backup_json(day, device_id)
        value = info.get("bytes")
        if info.get("collected") is True and isinstance(value, int) and value > 0:
            return value
        return None

    def json_bytes(self, day: str, device_id: str) -> int | None:
        info = self.backup_json(day, device_id)
        value = info.get("bytes")
        if info.get("collected") is True and isinstance(value, int) and value > 0:
            return value
        return None

    def same_size(self, a: str, b: str, device_id: str) -> bool | None:
        """Compare two days' backups by one byte source only; None when not comparable."""
        sizes_a, sizes_b = self.cfg_sizes(a), self.cfg_sizes(b)
        if device_id in sizes_a and device_id in sizes_b:
            return sizes_a[device_id] == sizes_b[device_id]
        json_a, json_b = self.json_bytes(a, device_id), self.json_bytes(b, device_id)
        if json_a is not None and json_b is not None:
            return json_a == json_b
        return None

    def has_backup(self, day: str, device_id: str) -> bool:
        if device_id in self.cfg_sizes(day):
            return True
        return self.backup_json(day, device_id).get("collected") is True


def _inspected_map(rows: Any) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not isinstance(rows, list):
        return out
    for row in rows:
        if isinstance(row, dict):
            device_id = str(row.get("device_id") or "").strip()
            if device_id:
                out[device_id] = row
    return out


def _index_month(
    conn: sqlite3.Connection, first: str, last: str
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, dict[str, Any]]]]:
    """day_index rows and per-device ``inspected`` projections for a date range."""
    day_rows: dict[str, dict[str, Any]] = {}
    inspected: dict[str, dict[str, dict[str, Any]]] = {}
    if get_schema_version(conn) < 2:
        return day_rows, inspected
    try:
        for row in conn.execute(
            "SELECT day, has_analysis_json, rebuilt_at FROM day_index"
            " WHERE day BETWEEN ? AND ?",
            (first, last),
        ):
            day_rows[str(row["day"])] = {
                "has_analysis_json": row["has_analysis_json"],
                "rebuilt_at": row["rebuilt_at"],
            }
        for row in conn.execute(
            "SELECT day, device_id, inspected FROM device_index"
            " WHERE day BETWEEN ? AND ? AND inspected IS NOT NULL",
            (first, last),
        ):
            try:
                parsed = json.loads(row["inspected"])
            except (TypeError, ValueError):
                continue
            if isinstance(parsed, dict):
                inspected.setdefault(str(row["day"]), {})[str(row["device_id"])] = parsed
    except sqlite3.Error:
        return {}, {}
    return day_rows, inspected


def _index_last_changes(conn: sqlite3.Connection, before: str) -> dict[str, str]:
    """Latest analysis-judged change per device on days strictly before ``before``."""
    out: dict[str, str] = {}
    if get_schema_version(conn) < 2:
        return out
    try:
        rows = conn.execute(
            "SELECT day, device_id, inspected FROM device_index"
            # Pre-filter on the index's own json.dumps spelling; the Python check below
            # stays authoritative. A bare '%changed%' would also match every "unchanged".
            " WHERE day < ? AND inspected LIKE '%\"backup_status\": \"changed\"%'"
            " ORDER BY day DESC",
            (before,),
        ).fetchall()
    except sqlite3.Error:
        return out
    for row in rows:
        device_id = str(row["device_id"])
        if device_id in out:
            continue
        try:
            parsed = json.loads(row["inspected"])
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and parsed.get("backup_status") == "changed":
            out[device_id] = str(row["day"])
    return out


def _analysis_by_day(
    root: Path,
    days: list[date],
    day_rows: dict[str, dict[str, Any]],
    index_inspected: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, dict[str, dict[str, Any]] | None]:
    """day -> {device_id: inspected row}, or None when that day has no valid analysis.

    The index projection is used when its row is current (same analysis presence as
    disk and carrying backup fields); otherwise the day's ``analysis.json`` is read.
    """
    out: dict[str, dict[str, dict[str, Any]] | None] = {}
    for day in days:
        key = day.isoformat()
        on_disk = daily_analysis_file(day, root).is_file()
        if not on_disk:
            out[key] = None
            continue
        row = day_rows.get(key)
        projected = index_inspected.get(key, {})
        if (
            row is not None
            and row.get("rebuilt_at") is not None
            and row.get("has_analysis_json") == 1
            and any("backup_status" in item for item in projected.values())
        ):
            out[key] = projected
            continue
        data = _load_json(daily_analysis_file(day, root))
        out[key] = _inspected_map(data.get("inspected")) if is_valid_analysis(data) else None
    return out


def _empty_cell(day: str) -> dict[str, Any]:
    return {
        "date": day,
        "present": False,
        "bytes": None,
        "status": STATUS_NONE,
        "basis": None,
        "previous_date": None,
        "delta_bytes": None,
        "change_summary": None,
        "downloadable": False,
    }


def _clean_date(value: Any) -> str | None:
    if isinstance(value, str) and DAY_RE.fullmatch(value):
        return value
    return None


class _DeviceWalker:
    """Builds one device's cells in date order and remembers its last backup."""

    def __init__(self, src: _Source, device_id: str, first: date) -> None:
        self.src = src
        self.device_id = device_id
        self.first = first
        self._last: tuple[str, int | None] | None = None
        self._seeded = False

    def _seed(self) -> None:
        """Latest backup before the month (bytes basis needs it). Newest first, stops early."""
        self._seeded = True
        limit = self.first.isoformat()
        candidates = set(_date_dir_names(self.src.root / "data"))
        if not self.src.demo:
            candidates |= set(_date_dir_names(self.src.root / "backups"))
        for day in sorted((d for d in candidates if d < limit), reverse=True):
            if self.src.has_backup(day, self.device_id):
                self._last = (day, self.src.size(day, self.device_id))
                return

    def previous(self) -> tuple[str, int | None] | None:
        if self._last is None and not self._seeded:
            self._seed()
        return self._last

    def remember(self, day: str, size: int | None) -> None:
        self._seeded = True
        self._last = (day, size)

    def cell(self, day: str, analysis: dict[str, dict[str, Any]] | None) -> dict[str, Any]:
        src = self.src
        device_id = self.device_id
        cell = _empty_cell(day)
        record: dict[str, Any] = (analysis or {}).get(device_id) or {}
        raw_status = record.get("backup_status")
        size = src.size(day, device_id)

        if isinstance(raw_status, str):
            status = _ANALYSIS_STATUS.get(raw_status)
            if status is None:  # not_applicable / unknown
                return cell
            cell["status"] = status
            cell["basis"] = "analysis"
            if status in (STATUS_CHANGED, STATUS_UNCHANGED):
                cell["previous_date"] = _clean_date(record.get("backup_previous_date"))
            if status == STATUS_CHANGED:
                summary = record.get("backup_change_summary")
                if isinstance(summary, str) and summary.strip():
                    cell["change_summary"] = redact_change_summary(summary.strip())
        elif src.has_backup(day, device_id):
            cell["basis"] = "bytes"
            prev = self.previous()
            same = src.same_size(prev[0], day, device_id) if prev is not None else None
            if prev is None or same is None:
                cell["status"] = STATUS_FIRST
            else:
                cell["previous_date"] = prev[0]
                cell["status"] = STATUS_UNCHANGED if same else STATUS_CHANGED
        elif device_id in src.data_dirs(day):
            cell["status"] = STATUS_MISSING
            cell["basis"] = "bytes"
        else:
            return cell

        present = cell["status"] in (STATUS_CHANGED, STATUS_UNCHANGED, STATUS_FIRST)
        cell["present"] = present
        if present:
            cell["bytes"] = size
            self.remember(day, size)
            prev_day = cell["previous_date"]
            if prev_day is not None and size is not None:
                prev_size = src.size(prev_day, device_id)
                if prev_size is not None:
                    cell["delta_bytes"] = size - prev_size
            cell["downloadable"] = not src.demo and device_id in src.cfg_sizes(day)
        return cell


def assemble_backups(
    root: Path,
    month: date,
    *,
    today: date,
    program_root: Path | None = None,
) -> dict[str, Any]:
    """``GET /api/backups`` payload: one row per inventory device, one cell per day."""
    first = month.replace(day=1)
    days = _month_days(first)
    day_keys = [d.isoformat() for d in days]
    past = [d for d in days if d <= today]
    src = _Source(root=root, demo=is_demo_root(root))
    inventory = load_inventory_full(root, program_root=program_root)

    day_rows: dict[str, dict[str, Any]] = {}
    index_inspected: dict[str, dict[str, dict[str, Any]]] = {}
    earlier_changes: dict[str, str] = {}
    conn = open_index_readonly(cockpit_index_file(root))
    if conn is not None:
        try:
            day_rows, index_inspected = _index_month(conn, day_keys[0], day_keys[-1])
            earlier_changes = _index_last_changes(conn, day_keys[0])
        finally:
            conn.close()
    analysis = _analysis_by_day(root, past, day_rows, index_inspected)

    devices: list[dict[str, Any]] = []
    changed_devices = changed_events = missing_events = 0
    for row in inventory:
        device_id = str(row.get("id") or "")
        if not DEVICE_ID_RE.fullmatch(device_id):
            continue
        walker = _DeviceWalker(src, device_id, first)
        cells: list[dict[str, Any]] = []
        for day in days:
            key = day.isoformat()
            if day > today:
                cells.append(_empty_cell(key))
            else:
                cells.append(walker.cell(key, analysis.get(key)))
        changes = [c["date"] for c in cells if c["status"] == STATUS_CHANGED]
        missing = sum(1 for c in cells if c["status"] == STATUS_MISSING)
        if changes:
            changed_devices += 1
        changed_events += len(changes)
        missing_events += missing
        enabled = row.get("enabled", True)
        entry: dict[str, Any] = {"device_id": device_id}
        entry.update({key: row.get(key) for key in _DEVICE_KEYS})
        entry["enabled"] = enabled if isinstance(enabled, bool) else True
        entry["month_changes"] = len(changes)
        entry["last_change"] = changes[-1] if changes else earlier_changes.get(device_id)
        entry["days"] = cells
        devices.append(entry)

    return {
        "month": f"{first.year:04d}-{first.month:02d}",
        "today": today.isoformat(),
        "days_in_month": len(days),
        "dates": day_keys,
        "dataset": dataset_info(root),
        "summary": {
            "device_total": len(devices),
            "changed_devices": changed_devices,
            "changed_events": changed_events,
            "missing_events": missing_events,
        },
        "devices": devices,
    }


# ------------------------------------------------------------------ download


def inventory_ids(root: Path, program_root: Path | None = None) -> set[str]:
    return {
        str(row["id"])
        for row in load_inventory_full(root, program_root=program_root)
        if isinstance(row.get("id"), str)
    }


def open_backup_file(root: Path, day: date, device_id: str) -> bytes | None:
    """Bytes of ``backups/<day>/<id>.cfg`` exactly as stored, or None.

    ``device_id`` must already be validated against the inventory. The path is built
    with ``aion.paths``; a symlink at the file or day folder, anything that resolves
    outside ``backups/<day>/``, and anything but a non-empty regular file is refused.
    """
    if not DEVICE_ID_RE.fullmatch(device_id):
        return None
    candidate = backups_device_file(device_id, day, root)
    try:
        if candidate.is_symlink() or candidate.parent.is_symlink():
            return None
        backups_root = (root / "backups").resolve()
        day_dir = candidate.parent.resolve()
        target = candidate.resolve()
        day_dir.relative_to(backups_root)
        target.relative_to(day_dir)
    except (OSError, ValueError):
        return None
    if target.name != f"{device_id}.cfg" or day_dir.name != day.isoformat():
        return None
    try:
        with target.open("rb") as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size <= 0:
                return None
            return fh.read()
    except OSError:
        return None

