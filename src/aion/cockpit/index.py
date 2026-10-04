"""Read-only SQLite index over local data/ and reports/ day folders.

Filesystem JSON remains the source of truth. This module never stores raw
CLI dumps or backup .cfg bodies. It does not call a model, SSH, or risk_engine.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.paths import (
    cockpit_index_file,
    daily_analysis_file,
    daily_inspection_html_file,
    data_day_dir,
    registration_xlsx_file,
    reports_day_dir,
    summary_profile_file,
)

SCHEMA_VERSION = "2"
_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PROFILES = ("basic", "standard")
_SEV_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_meta (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS day_index (
  day TEXT PRIMARY KEY,
  data_present INTEGER NOT NULL DEFAULT 0,
  reports_present INTEGER NOT NULL DEFAULT 0,
  basic_eligible INTEGER,
  basic_attempted INTEGER,
  basic_succeeded INTEGER,
  basic_failed INTEGER,
  standard_eligible INTEGER,
  standard_attempted INTEGER,
  standard_succeeded INTEGER,
  standard_failed INTEGER,
  has_analysis_json INTEGER NOT NULL DEFAULT 0,
  has_daily_inspection_html INTEGER NOT NULL DEFAULT 0,
  has_registration_xlsx INTEGER NOT NULL DEFAULT 0,
  rebuilt_at TEXT NOT NULL,
  inspected_count INTEGER,
  high_risk_count INTEGER,
  info_risk_count INTEGER,
  risk_total INTEGER,
  analysis_health_score INTEGER,
  analysis_risk_level TEXT
);

CREATE TABLE IF NOT EXISTS device_index (
  day TEXT NOT NULL,
  device_id TEXT NOT NULL,
  basic_status TEXT,
  standard_status TEXT,
  risk_level TEXT,
  inspected TEXT,
  parse_warnings TEXT,
  PRIMARY KEY (day, device_id)
);
"""


@dataclass(frozen=True)
class RebuildResult:
    index_path: Path
    days: tuple[date, ...]


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def day_from_dirname(name: str) -> date | None:
    if not _DATE_DIR_RE.match(name):
        return None
    try:
        return parse_iso_date(name)
    except ValueError:
        return None


def discover_days(root: Path) -> list[date]:
    """Union of data/YYYY-MM-DD and reports/YYYY-MM-DD directory names."""
    found: set[date] = set()
    for parent in (root / "data", root / "reports"):
        if not parent.is_dir():
            continue
        try:
            entries = list(parent.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not entry.is_dir():
                continue
            day = day_from_dirname(entry.name)
            if day is not None:
                found.add(day)
    return sorted(found)


def _remove_db_files(path: Path) -> None:
    path.unlink(missing_ok=True)
    Path(f"{path}-wal").unlink(missing_ok=True)
    Path(f"{path}-shm").unlink(missing_ok=True)
    Path(f"{path}-journal").unlink(missing_ok=True)


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA_SQL)
    row = conn.execute(
        "SELECT value FROM schema_meta WHERE key = 'version'"
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO schema_meta(key, value) VALUES ('version', ?)",
            (SCHEMA_VERSION,),
        )
        conn.commit()
        return
    if str(row[0]) != SCHEMA_VERSION:
        conn.executescript(
            "DROP TABLE IF EXISTS device_index;"
            "DROP TABLE IF EXISTS day_index;"
            "DROP TABLE IF EXISTS schema_meta;"
        )
        conn.executescript(_SCHEMA_SQL)
        conn.execute(
            "INSERT INTO schema_meta(key, value) VALUES ('version', ?)",
            (SCHEMA_VERSION,),
        )
        conn.commit()


def connect_index(path: Path) -> sqlite3.Connection:
    """Open the index DB, recreating the file if it is missing or unusable."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def _open() -> sqlite3.Connection:
        conn = sqlite3.connect(str(path))
        conn.row_factory = sqlite3.Row
        return conn

    conn = None
    try:
        conn = _open()
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        check = conn.execute("PRAGMA integrity_check").fetchone()
        if check is None or str(check[0]).lower() != "ok":
            raise sqlite3.DatabaseError("cockpit index failed integrity_check")
        _ensure_schema(conn)
        return conn
    except sqlite3.Error:
        if conn is not None:
            conn.close()
        _remove_db_files(path)
        conn = _open()
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        _ensure_schema(conn)
        return conn


def _summary_counts(data: dict[str, Any] | None) -> dict[str, int | None]:
    empty: dict[str, int | None] = {
        "eligible": None,
        "attempted": None,
        "succeeded": None,
        "failed": None,
    }
    if not isinstance(data, dict):
        return empty
    attempted = _as_int(data.get("attempted_count"))
    if attempted is None:
        devices = data.get("devices")
        if isinstance(devices, list):
            attempted = sum(
                1
                for row in devices
                if isinstance(row, dict) and row.get("status") in ("ok", "fail")
            )
    return {
        "eligible": _as_int(data.get("eligible_count")),
        "attempted": attempted,
        "succeeded": _as_int(data.get("succeeded_count")),
        "failed": _as_int(data.get("failed_count")),
    }


def _device_statuses(data: dict[str, Any] | None) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    if not isinstance(data, dict):
        return out
    devices = data.get("devices")
    if not isinstance(devices, list):
        return out
    for row in devices:
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "").strip()
        if not device_id:
            continue
        status = row.get("status")
        text = str(status).strip() if status is not None else ""
        out[device_id] = text or None
    return out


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


def _risk_by_device(analysis: Any) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    if not isinstance(analysis, dict):
        return out
    for row in analysis.get("inspected") or []:
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "").strip()
        if not device_id:
            continue
        out[device_id] = _worst_severity(row.get("worst_severity"))
    for row in analysis.get("risks") or []:
        if not isinstance(row, dict):
            continue
        device_id = str(row.get("device_id") or "").strip()
        if not device_id:
            continue
        merged = _worst_severity(out.get(device_id), row.get("severity"))
        out[device_id] = merged
    return out


def rebuild_day(
    conn: sqlite3.Connection,
    day: date,
    *,
    root: Path,
    rebuilt_at: datetime | None = None,
) -> None:
    """Replace index rows for one calendar day. Missing folders do not raise."""
    day_key = day.isoformat()
    stamp = (rebuilt_at or datetime.now()).replace(microsecond=0).isoformat(
        sep=" "
    )
    data_dir = data_day_dir(day, root)
    reports_dir = reports_day_dir(day, root)
    data_present = data_dir.is_dir()
    reports_present = reports_dir.is_dir()

    counts: dict[str, dict[str, int | None]] = {}
    statuses: dict[str, dict[str, str | None]] = {}
    for profile in _PROFILES:
        raw = _load_json(summary_profile_file(profile, day, root))
        payload = raw if isinstance(raw, dict) else None
        counts[profile] = _summary_counts(payload)
        statuses[profile] = _device_statuses(payload)

    analysis_path = daily_analysis_file(day, root)
    html_path = daily_inspection_html_file(day, root)
    xlsx_path = registration_xlsx_file(day, root)
    has_analysis = analysis_path.is_file()
    analysis = _load_json(analysis_path) if has_analysis else None
    risks = _risk_by_device(analysis)

    device_ids: set[str] = set()
    device_ids.update(statuses["basic"])
    device_ids.update(statuses["standard"])
    device_ids.update(risks)

    inspected_count = None
    analysis_health_score = None
    analysis_risk_level = None
    inspected_map = {}
    if isinstance(analysis, dict):
        inspected_count = _as_int(analysis.get("inspected_count"))
        inspected_list = analysis.get("inspected") or []
        if inspected_count is None and isinstance(inspected_list, list):
            inspected_count = len(inspected_list)
        analysis_health_score = _as_int(analysis.get("health_score"))
        val = analysis.get("risk_level")
        analysis_risk_level = str(val) if val is not None else None
        if isinstance(inspected_list, list):
            for row in inspected_list:
                if isinstance(row, dict) and row.get("device_id"):
                    # copy the row so we don't mutate the original analysis dictionary
                    inspected_map[str(row["device_id"]).strip()] = dict(row)
        
        risks_list = analysis.get("risks") or []
        if isinstance(risks_list, list):
            for row in risks_list:
                if not isinstance(row, dict): continue
                dev_id = str(row.get("device_id") or "").strip()
                if not dev_id: continue
                if "clock_unreliable" in row or "device_recorded_time" in row:
                    if dev_id not in inspected_map:
                        inspected_map[dev_id] = {}
                    if "clock_unreliable" in row and "clock_unreliable" not in inspected_map[dev_id]:
                        inspected_map[dev_id]["clock_unreliable"] = row["clock_unreliable"]
                    if "device_recorded_time" in row and "device_recorded_time" not in inspected_map[dev_id]:
                        inspected_map[dev_id]["device_recorded_time"] = row["device_recorded_time"]
    
    device_ids.update(inspected_map.keys())

    conn.execute("DELETE FROM device_index WHERE day = ?", (day_key,))
    conn.execute("DELETE FROM day_index WHERE day = ?", (day_key,))
    conn.execute(
        """
        INSERT INTO day_index (
          day, data_present, reports_present,
          basic_eligible, basic_attempted, basic_succeeded, basic_failed,
          standard_eligible, standard_attempted, standard_succeeded, standard_failed,
          has_analysis_json, has_daily_inspection_html, has_registration_xlsx,
          rebuilt_at, inspected_count, high_risk_count, info_risk_count, risk_total,
          analysis_health_score, analysis_risk_level
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day_key,
            int(data_present),
            int(reports_present),
            counts["basic"]["eligible"],
            counts["basic"]["attempted"],
            counts["basic"]["succeeded"],
            counts["basic"]["failed"],
            counts["standard"]["eligible"],
            counts["standard"]["attempted"],
            counts["standard"]["succeeded"],
            counts["standard"]["failed"],
            int(has_analysis),
            int(html_path.is_file()),
            int(xlsx_path.is_file()),
            stamp,
            inspected_count,
            None, # high_risk_count computed in read_model
            None, # info_risk_count computed in read_model
            None, # risk_total computed in read_model
            analysis_health_score,
            analysis_risk_level,
        ),
    )
    warnings_map = {}
    if isinstance(analysis, dict):
        warnings = analysis.get("parse_warnings")
        if isinstance(warnings, list):
            for row in warnings:
                if isinstance(row, dict) and row.get("device_id"):
                    dev_id = str(row["device_id"]).strip()
                    warnings_map.setdefault(dev_id, []).append(row)
                    device_ids.add(dev_id)

    for device_id in sorted(device_ids):
        inspected_str = None
        if device_id in inspected_map:
            inspected_str = json.dumps(inspected_map[device_id], ensure_ascii=False)
            
        warn_list = warnings_map.get(device_id)
        warn_str = json.dumps(warn_list, ensure_ascii=False) if warn_list else None
            
        conn.execute(
            """
            INSERT INTO device_index (
              day, device_id, basic_status, standard_status, risk_level, inspected, parse_warnings
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day_key,
                device_id,
                statuses["basic"].get(device_id),
                statuses["standard"].get(device_id),
                risks.get(device_id),
                inspected_str,
                warn_str,
            ),
        )
    conn.commit()


def rebuild_index(
    root: Path,
    *,
    day: date | None = None,
    all_days: bool = False,
    now: datetime | None = None,
    index_path: Path | None = None,
) -> RebuildResult:
    if all_days and day is not None:
        raise ValueError("--date and --all-days are mutually exclusive")
    path = index_path or cockpit_index_file(root)
    stamp = now or datetime.now()
    conn = connect_index(path)
    try:
        if all_days:
            days = discover_days(root)
            keep = {d.isoformat() for d in days}
            for item in days:
                rebuild_day(conn, item, root=root, rebuilt_at=stamp)
            if keep:
                placeholders = ",".join("?" for _ in keep)
                conn.execute(
                    f"DELETE FROM device_index WHERE day NOT IN ({placeholders})",
                    tuple(keep),
                )
                conn.execute(
                    f"DELETE FROM day_index WHERE day NOT IN ({placeholders})",
                    tuple(keep),
                )
            else:
                conn.execute("DELETE FROM device_index")
                conn.execute("DELETE FROM day_index")
            conn.commit()
        else:
            target = day or date.today()
            days = [target]
            rebuild_day(conn, target, root=root, rebuilt_at=stamp)
        return RebuildResult(index_path=path, days=tuple(days))
    finally:
        conn.close()
