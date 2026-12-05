"""Read-only SQLite index over local data/ and reports/ day folders.

Filesystem JSON remains the source of truth. This module never stores raw
CLI dumps or backup .cfg bodies. It does not call a model, SSH, or risk_engine.
The healthy-device columns use ``aion.health`` (pure, same as the report).
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.health import analysis_fleet_health
from aion.paths import (
    cockpit_index_file,
    daily_analysis_file,
    daily_inspection_html_file,
    data_day_dir,
    registration_xlsx_file,
    reports_day_dir,
    summary_profile_file,
)

SCHEMA_VERSION = "3"
_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PROFILES = ("basic", "standard")
_SEV_RANK = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
_HIGH_RISK = frozenset({"P0", "P1", "P2"})

_INSPECTED_PROJECTION_KEYS = (
    "hostname",
    "management_ip",
    "vendor",
    "role",
    "basic_status",
    "standard_status",
    "worst_severity",
    "device_score",
    "backup_status",
    "backup_status_label",
    "backup_change_summary",
    "backup_previous_date",
    "cpu_percent",
    "memory_percent",
    "cpu_delta",
    "memory_delta",
    "clock_note",
    "ntp_status",
    "clock_status",
    "ntp_synchronized",
    "clock_unreliable",
    "device_recorded_time",
)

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
  healthy_devices INTEGER,
  healthy_rate INTEGER,
  analysis_risk_level TEXT
);

CREATE TABLE IF NOT EXISTS device_index (
  day TEXT NOT NULL,
  device_id TEXT NOT NULL,
  basic_status TEXT,
  standard_status TEXT,
  risk_level TEXT,
  inspected TEXT,
  risks TEXT,
  parse_warnings TEXT,
  parse_warning_count INTEGER DEFAULT 0,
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


def _as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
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


def _is_transient_lock_error(err: BaseException) -> bool:
    """Return True if the error is a transient SQLite locking/busy contention."""
    if not isinstance(err, sqlite3.OperationalError):
        return False
    msg = str(err).lower()
    if "database is locked" in msg or "database is busy" in msg:
        return True
    error_name = getattr(err, "sqlite_errorname", "")
    if error_name in ("SQLITE_BUSY", "SQLITE_LOCKED", "SQLITE_BUSY_RECOVERY", "SQLITE_BUSY_SNAPSHOT"):
        return True
    error_code = getattr(err, "sqlite_errorcode", None)
    if error_code in (5, 6, 261, 517):
        return True
    return False


def _is_confirmed_corruption(err: BaseException) -> bool:
    """Return True if the error indicates confirmed database file corruption."""
    if _is_transient_lock_error(err):
        return False
    msg = str(err).lower()
    if (
        "file is not a database" in msg
        or "file is encrypted or is not a database" in msg
        or "database disk image is malformed" in msg
        or "malformed database schema" in msg
        or "cockpit index failed integrity_check" in msg
        or "unsupported file format" in msg
    ):
        return True
    error_name = getattr(err, "sqlite_errorname", "")
    if error_name in ("SQLITE_CORRUPT", "SQLITE_NOTADB", "SQLITE_CORRUPT_VTAB", "SQLITE_CORRUPT_INDEX"):
        return True
    error_code = getattr(err, "sqlite_errorcode", None)
    if error_code in (11, 26):  # SQLITE_CORRUPT = 11, SQLITE_NOTADB = 26
        return True
    return False


_VALID_SEVERITIES = frozenset({"P0", "P1", "P2", "P3"})


def is_valid_analysis(data: Any) -> bool:
    """Strict structural validity check for analysis.json payload.

    Distinguishes syntactically valid but structurally invalid JSON (e.g. {},
    {'inspected': 'bad'}, {'risks': 123}, {'parse_warnings': 'invalid'}).

    Contract requirements:
    - risks must be a list of dicts with non-empty string device_id and
      severity strictly belonging to P0 / P1 / P2 / P3.
    - parse_warnings profile/summary warnings with device_id="" strictly require
      profile to belong to producer profiles ('basic' / 'standard').
    - parse_warnings device-level warnings require non-empty string device_id.
    - Malformed records fail closed.
    """
    if not isinstance(data, dict):
        return False
    if not data:
        return False
    inspected = data.get("inspected")
    if not isinstance(inspected, list):
        return False
    for item in inspected:
        if not isinstance(item, dict):
            return False
        dev_id = item.get("device_id")
        if not isinstance(dev_id, str) or not dev_id.strip():
            return False
    risks = data.get("risks")
    if not isinstance(risks, list):
        return False
    for item in risks:
        if not isinstance(item, dict):
            return False
        dev_id = item.get("device_id")
        if not isinstance(dev_id, str) or not dev_id.strip():
            return False
        if "severity" not in item:
            return False
        sev = item["severity"]
        if not isinstance(sev, str) or sev not in _VALID_SEVERITIES:
            return False
    if "parse_warnings" in data:
        warnings = data["parse_warnings"]
        if not isinstance(warnings, list):
            return False
        for item in warnings:
            if not isinstance(item, dict):
                return False
            if "device_id" not in item:
                return False
            dev_id = item["device_id"]
            if not isinstance(dev_id, str):
                return False
            if dev_id == "":
                profile = item.get("profile")
                if not isinstance(profile, str) or profile not in _PROFILES:
                    return False
            elif not dev_id.strip():
                return False
    return True


def _ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        """
    )
    row = conn.execute(
        "SELECT value FROM schema_meta WHERE key = 'version'"
    ).fetchone()
    current_version = str(row[0]) if row and row[0] is not None else None

    conn.executescript(_SCHEMA_SQL)

    if current_version is None:
        conn.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('version', ?)",
            (SCHEMA_VERSION,),
        )
        conn.commit()
        return

    if current_version != SCHEMA_VERSION:
        day_cols = {
            str(col[1])
            for col in conn.execute("PRAGMA table_info(day_index)").fetchall()
        }
        _day_new_cols = (
            ("inspected_count", "INTEGER"),
            ("high_risk_count", "INTEGER"),
            ("info_risk_count", "INTEGER"),
            ("risk_total", "INTEGER"),
            ("healthy_devices", "INTEGER"),
            ("healthy_rate", "INTEGER"),
            ("analysis_risk_level", "TEXT"),
        )
        for col_name, col_type in _day_new_cols:
            if col_name not in day_cols:
                conn.execute(f"ALTER TABLE day_index ADD COLUMN {col_name} {col_type};")
        # LAN-159: the summed fleet score is gone. Rows from v2 keep NULL healthy_*
        # until rebuilt; the read model then reads analysis.json for that day.
        if "analysis_health_score" in day_cols:
            conn.execute("ALTER TABLE day_index DROP COLUMN analysis_health_score;")

        dev_cols = {
            str(col[1])
            for col in conn.execute("PRAGMA table_info(device_index)").fetchall()
        }
        _dev_new_cols = (
            ("inspected", "TEXT"),
            ("risks", "TEXT"),
            ("parse_warnings", "TEXT"),
            ("parse_warning_count", "INTEGER DEFAULT 0"),
        )
        for col_name, col_type in _dev_new_cols:
            if col_name not in dev_cols:
                conn.execute(f"ALTER TABLE device_index ADD COLUMN {col_name} {col_type};")

        conn.execute(
            "UPDATE schema_meta SET value = ? WHERE key = 'version'",
            (SCHEMA_VERSION,),
        )
        conn.commit()


def connect_index(path: Path) -> sqlite3.Connection:
    """Open the index DB, recreating the file if it is missing or unusable."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def _open() -> sqlite3.Connection:
        conn = sqlite3.connect(str(path))
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.row_factory = sqlite3.Row
            return conn
        except BaseException:
            conn.close()
            raise

    conn: sqlite3.Connection | None = None
    try:
        conn = _open()
        check = conn.execute("PRAGMA integrity_check").fetchone()
        if check is None or str(check[0]).lower() != "ok":
            raise sqlite3.DatabaseError("cockpit index failed integrity_check")
        _ensure_schema(conn)
        return conn
    except sqlite3.Error as err:
        if conn is not None:
            conn.close()
            conn = None
        if _is_transient_lock_error(err):
            raise
        if not _is_confirmed_corruption(err):
            raise
        _remove_db_files(path)
        conn = _open()
        try:
            _ensure_schema(conn)
            return conn
        except BaseException:
            conn.close()
            raise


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
    has_analysis_file = analysis_path.is_file()
    analysis_raw = _load_json(analysis_path) if has_analysis_file else None
    analysis = analysis_raw if is_valid_analysis(analysis_raw) else None
    risks = _risk_by_device(analysis)

    inspected_count: int | None = None
    high_risk_count: int | None = None
    info_risk_count: int | None = None
    risk_total: int | None = None
    healthy_devices: int | None = None
    healthy_rate: int | None = None
    analysis_risk_level: str | None = None

    inspected_map: dict[str, dict[str, Any]] = {}
    risks_by_device: dict[str, list[dict[str, Any]]] = {}
    warnings_by_device: dict[str, list[dict[str, Any]]] = {}

    if analysis is not None:
        raw_inspected = analysis.get("inspected")
        inspected_list = raw_inspected if isinstance(raw_inspected, list) else []
        inspected_count = _as_int(analysis.get("inspected_count"))
        if inspected_count is None:
            inspected_count = len(inspected_list)

        healthy_devices, healthy_rate = analysis_fleet_health(analysis)
        level_raw = analysis.get("risk_level")
        analysis_risk_level = str(level_raw).strip() if level_raw is not None else None

        # Precompute risk counts based on device risk rollups
        high_ids = {d for d, r in risks.items() if r in _HIGH_RISK}
        info_ids = {d for d, r in risks.items() if r == "P3"}
        high_risk_count = len(high_ids)
        info_risk_count = len(info_ids)
        risk_total = len(high_ids | info_ids)

        for row in inspected_list:
            if not isinstance(row, dict):
                continue
            dev_id = str(row.get("device_id") or "").strip()
            if not dev_id:
                continue
            projected = {
                k: row[k]
                for k in _INSPECTED_PROJECTION_KEYS
                if k in row and row[k] is not None
            }
            inspected_map[dev_id] = projected

        raw_risks = analysis.get("risks")
        risks_list = raw_risks if isinstance(raw_risks, list) else []
        for row in risks_list:
            if not isinstance(row, dict):
                continue
            dev_id = str(row.get("device_id") or "").strip()
            if not dev_id:
                continue
            risks_by_device.setdefault(dev_id, []).append(row)
            if "clock_unreliable" in row or "device_recorded_time" in row:
                if dev_id not in inspected_map:
                    inspected_map[dev_id] = {}
                if "clock_unreliable" in row and "clock_unreliable" not in inspected_map[dev_id]:
                    b = _as_bool(row.get("clock_unreliable"))
                    if b is not None:
                        inspected_map[dev_id]["clock_unreliable"] = b
                if "device_recorded_time" in row and "device_recorded_time" not in inspected_map[dev_id]:
                    t = str(row.get("device_recorded_time") or "").strip()
                    if t:
                        inspected_map[dev_id]["device_recorded_time"] = t

        raw_warns = analysis.get("parse_warnings")
        warns_list = raw_warns if isinstance(raw_warns, list) else []
        for row in warns_list:
            if not isinstance(row, dict):
                continue
            dev_id = str(row.get("device_id") or "").strip()
            if not dev_id:
                continue
            warnings_by_device.setdefault(dev_id, []).append(row)

    device_ids: set[str] = set()
    device_ids.update(statuses["basic"])
    device_ids.update(statuses["standard"])
    device_ids.update(risks)
    device_ids.update(inspected_map)
    device_ids.update(risks_by_device)
    device_ids.update(warnings_by_device)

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
          healthy_devices, healthy_rate, analysis_risk_level
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            int(has_analysis_file),
            int(html_path.is_file()),
            int(xlsx_path.is_file()),
            stamp,
            inspected_count,
            high_risk_count,
            info_risk_count,
            risk_total,
            healthy_devices,
            healthy_rate,
            analysis_risk_level,
        ),
    )
    for device_id in sorted(device_ids):
        inspected_val = (
            json.dumps(inspected_map[device_id], ensure_ascii=False)
            if device_id in inspected_map
            else None
        )
        risks_val = (
            json.dumps(risks_by_device[device_id], ensure_ascii=False)
            if device_id in risks_by_device
            else None
        )
        warns_val = (
            json.dumps(warnings_by_device[device_id], ensure_ascii=False)
            if device_id in warnings_by_device
            else None
        )
        warn_cnt = len(warnings_by_device[device_id]) if device_id in warnings_by_device else 0

        conn.execute(
            """
            INSERT INTO device_index (
              day, device_id, basic_status, standard_status, risk_level,
              inspected, risks, parse_warnings, parse_warning_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day_key,
                device_id,
                statuses["basic"].get(device_id),
                statuses["standard"].get(device_id),
                risks.get(device_id),
                inspected_val,
                risks_val,
                warns_val,
                warn_cnt,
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
        _settle_journal_for_readers(conn)
        return RebuildResult(index_path=path, days=tuple(days))
    finally:
        conn.close()


def _settle_journal_for_readers(conn: sqlite3.Connection) -> None:
    """Leave the finished index in rollback-journal (DELETE) mode (LAN-172).

    Writers use WAL while rebuilding, but a WAL database cannot be opened with
    ``?mode=ro`` from a directory the reader cannot write (the cloud demo runs
    under ``ProtectSystem=strict``; ``aionweb`` on aiom only reads ``data/``):
    SQLite has to create ``-shm``. A DELETE-mode file needs only a shared lock.
    If a reader holds the file and the switch stays busy, keep WAL: readers then
    fall back to JSON as before, and the next rebuild tries again.
    """
    try:
        conn.execute("PRAGMA journal_mode=DELETE;").fetchone()
    except sqlite3.OperationalError:
        pass
