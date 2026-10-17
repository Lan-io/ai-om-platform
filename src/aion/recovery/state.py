"""Classify one business day's pipeline artifacts.

Collection completeness follows the on-disk summary, not the exit code alone.
A batch with ``exit=1`` and matching device counts is complete and must not
be collected again. An open start, meta without a summary, a second collection
start, or a summary that disagrees with the log is ambiguous: the coordinator
stops instead of running ``--all`` over that day. A stage log that exists but
cannot be read is ambiguous too, never an empty log: a stale summary must not
masquerade as a finished run.

Report and registration may be stale after an earlier exit. One later repair
is allowed only when every previous start already has an exit. A second stale
repair, or any start that is still open, stops.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

STAGES: tuple[str, ...] = ("basic", "standard", "report", "registration")

LOG_PREFIX: dict[str, str] = {
    "basic": "basic-all",
    "standard": "standard-all",
    "report": "report-daily",
    "registration": "registration",
}

_PROFILES = ("basic", "standard")


@dataclass(frozen=True)
class Decision:
    kind: str
    reason: str


@dataclass(frozen=True)
class LogParse:
    starts: tuple[datetime, ...]
    exits: tuple[tuple[datetime, int], ...]
    missing: bool
    error: bool = False


def classify_stage(root: Path, day: str, stage: str) -> Decision:
    if stage in _PROFILES:
        return _classify_collection(root, day, stage)
    if stage == "report":
        return _classify_report(root, day)
    if stage == "registration":
        return _classify_registration(root, day)
    return Decision("ambiguous", "unknown_stage")


def stage_log_path(root: Path, stage: str, day: str) -> Path:
    return Path(root) / "logs" / f"{LOG_PREFIX[stage]}-{day}.log"


def recovery_log_path(root: Path, day: str) -> Path:
    return Path(root) / "logs" / f"recovery-{day}.log"


def recovery_stage_log_path(root: Path, stage: str, day: str) -> Path:
    """Recovery-run stdout/stderr log. Kept out of the wrapper marker log."""
    return Path(root) / "logs" / f"recovery-{stage}-{day}.log"


def parse_wrapper_log(path: Path) -> LogParse:
    if not path.is_file():
        return LogParse((), (), True)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        # The file exists but cannot be read. That is a read error, not an
        # empty log: callers must fail closed instead of judging the day from
        # a summary that may be stale or half-written.
        return LogParse((), (), False, error=True)
    starts: list[datetime] = []
    exits: list[tuple[datetime, int]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if "] start " in line or line.endswith("] start"):
            stamp = _bracket_stamp(line)
            if stamp is None:
                continue
            starts.append(stamp)
            continue
        marker = "] exit="
        if marker in line:
            stamp = _bracket_stamp(line)
            code_text = line.split("exit=", 1)[1].strip()
            if stamp is None or not code_text.isdigit():
                exits.append((datetime.min, -1))
                continue
            exits.append((stamp, int(code_text)))
    return LogParse(tuple(starts), tuple(exits), False)


def _classify_collection(root: Path, day: str, profile: str) -> Decision:
    log = parse_wrapper_log(stage_log_path(root, profile, day))
    if log.error:
        return Decision("ambiguous", "log_unreadable")
    problem = _pairing(log, strict_single=True)
    if problem:
        return Decision("ambiguous", problem)
    summary_path = root / "data" / day / f"summary_{profile}.json"
    if summary_path.is_file():
        payload = _load_json(summary_path)
        if not isinstance(payload, dict):
            return Decision("ambiguous", "summary_unreadable")
        reason = _summary_problem(payload, profile, day)
        if reason:
            return Decision("ambiguous", reason)
        if log.starts:
            agree = _exit_agrees(log, payload)
            if agree:
                return Decision("ambiguous", agree)
        return Decision("complete", "batch_complete")
    if _has_meta(root, day, profile):
        return Decision("ambiguous", "meta_without_summary")
    if log.starts:
        return Decision("ambiguous", "finished_without_summary")
    return Decision("not_started", "no_batch")


def _classify_report(root: Path, day: str) -> Decision:
    basic = _classify_collection(root, day, "basic")
    standard = _classify_collection(root, day, "standard")
    if basic.kind == "ambiguous" or standard.kind == "ambiguous":
        return Decision("blocked", "collection_ambiguous")
    if basic.kind != "complete" or standard.kind != "complete":
        return Decision("blocked", "collection_incomplete")
    log = parse_wrapper_log(stage_log_path(root, "report", day))
    if log.error:
        return Decision("ambiguous", "log_unreadable")
    problem = _pairing(log, strict_single=False)
    if problem:
        return Decision("ambiguous", problem)
    fresh = _report_fresh(root, day)
    if fresh is None:
        if len(log.starts) >= 2:
            return Decision("ambiguous", "duplicate_start")
        return Decision("not_started", "report_not_current")
    if log.starts:
        last = log.exits[-1]
        if last[1] != 0:
            return Decision("ambiguous", "exit_summary_conflict")
        if fresh < log.starts[-1]:
            return Decision("ambiguous", "finished_before_start")
    return Decision("complete", "report_current")


def _classify_registration(root: Path, day: str) -> Decision:
    report = _classify_report(root, day)
    if report.kind == "ambiguous":
        return Decision("blocked", "report_ambiguous")
    if report.kind != "complete":
        return Decision("blocked", "report_incomplete")
    log = parse_wrapper_log(stage_log_path(root, "registration", day))
    if log.error:
        return Decision("ambiguous", "log_unreadable")
    problem = _pairing(log, strict_single=False)
    if problem:
        return Decision("ambiguous", problem)
    status = _registration_status(root, day)
    if status == "unreadable":
        return Decision("ambiguous", "index_unreadable")
    if status == "current":
        return Decision("complete", "registration_current")
    if len(log.starts) >= 2:
        return Decision("ambiguous", "duplicate_start")
    return Decision("not_started", "registration_not_current")


def _pairing(log: LogParse, *, strict_single: bool) -> str | None:
    if len(log.starts) > len(log.exits):
        return "start_without_exit"
    if len(log.exits) > len(log.starts):
        return "exit_without_start"
    if any(code < 0 for _, code in log.exits):
        return "exit_unreadable"
    if strict_single and len(log.starts) > 1:
        return "duplicate_start"
    return None


def _summary_problem(payload: dict[str, Any], profile: str, day: str) -> str | None:
    if payload.get("profile") != profile:
        return "summary_profile"
    if payload.get("mode") != "all":
        return "summary_mode"
    if payload.get("fail_fast") is not False:
        return "summary_fail_fast"
    if payload.get("collection_date") != day:
        return "summary_date"
    eligible = _int_field(payload, "eligible_count")
    attempted = _int_field(payload, "attempted_count")
    succeeded = _int_field(payload, "succeeded_count")
    failed = _int_field(payload, "failed_count")
    skipped = _int_field(payload, "skipped_count")
    not_attempted = _int_field(payload, "not_attempted_count")
    counts = (eligible, attempted, succeeded, failed, skipped, not_attempted)
    if any(item is None for item in counts):
        return "summary_counts"
    assert eligible is not None and attempted is not None
    assert succeeded is not None and failed is not None
    assert skipped is not None and not_attempted is not None
    if attempted != eligible or not_attempted != 0:
        return "summary_partial"
    if succeeded + failed + skipped != attempted:
        return "summary_counts"
    devices = payload.get("devices")
    if not isinstance(devices, list) or len(devices) != attempted:
        return "summary_devices"
    ok_rows = 0
    fail_rows = 0
    for row in devices:
        if not isinstance(row, dict):
            return "summary_devices"
        status = row.get("status")
        if status == "ok":
            ok_rows += 1
        elif status == "fail":
            fail_rows += 1
        elif status == "skipped":
            continue
        else:
            return "summary_devices"
    if ok_rows != succeeded or fail_rows != failed:
        return "summary_devices"
    if _parse_ts(payload.get("started_at")) is None:
        return "summary_timestamps"
    if _parse_ts(payload.get("finished_at")) is None:
        return "summary_timestamps"
    return None


def _exit_agrees(log: LogParse, payload: dict[str, Any]) -> str | None:
    finished = _parse_ts(payload.get("finished_at"))
    assert finished is not None
    start = log.starts[-1]
    exit_at, code = log.exits[-1]
    if exit_at < start or finished < start:
        return "finished_before_start"
    failed = _int_field(payload, "failed_count")
    success = payload.get("success")
    if code == 0:
        if failed != 0 or success is not True:
            return "exit_summary_conflict"
        return None
    if code == 1:
        if failed is None or failed <= 0 or success is not False:
            return "exit_summary_conflict"
        return None
    return "exit_summary_conflict"


def _report_fresh(root: Path, day: str) -> datetime | None:
    """Return the report timestamp when the report matches both summaries."""
    analysis_path = root / "reports" / day / "analysis.json"
    html_path = root / "reports" / day / "daily_inspection.html"
    if not analysis_path.is_file() or not html_path.is_file():
        return None
    payload = _load_json(analysis_path)
    if not isinstance(payload, dict) or payload.get("date") != day:
        return None
    profiles = payload.get("profiles")
    if not isinstance(profiles, dict):
        return None
    finished: list[datetime] = []
    for name in _PROFILES:
        block = profiles.get(name)
        if not isinstance(block, dict):
            return None
        if block.get("present") is not True or block.get("incomplete") is not False:
            return None
        stamp = _parse_ts(block.get("finished_at"))
        summary = _load_json(root / "data" / day / f"summary_{name}.json")
        if stamp is None or not isinstance(summary, dict):
            return None
        summary_finished = _parse_ts(summary.get("finished_at"))
        if summary_finished is None or stamp != summary_finished:
            return None
        finished.append(summary_finished)
    latest = max(finished)
    generated = _parse_ts(payload.get("generated_at"))
    if generated is None or generated < latest:
        return None
    if _mtime(analysis_path) < latest or _mtime(html_path) < latest:
        return None
    return generated


def _registration_status(root: Path, day: str) -> str:
    xlsx_path = root / "reports" / day / "registration.xlsx"
    row = _read_day_index(root, day)
    if isinstance(row, dict) and row.get("error"):
        return "unreadable"
    if _registration_current(root, day):
        return "current"
    if not xlsx_path.is_file() and row is None:
        return "missing"
    return "mismatch"


def _registration_current(root: Path, day: str) -> bool:
    analysis_path = root / "reports" / day / "analysis.json"
    xlsx_path = root / "reports" / day / "registration.xlsx"
    if not analysis_path.is_file() or not xlsx_path.is_file():
        return False
    if _mtime(xlsx_path) < _mtime(analysis_path):
        return False
    generated = _report_fresh(root, day)
    if generated is None:
        return False
    row = _read_day_index(root, day)
    if not isinstance(row, dict):
        return False
    if row.get("error"):
        return False
    if int(row.get("has_analysis_json") or 0) != 1:
        return False
    if int(row.get("has_daily_inspection_html") or 0) != 1:
        return False
    if int(row.get("has_registration_xlsx") or 0) != 1:
        return False
    rebuilt = _parse_ts(row.get("rebuilt_at"))
    if rebuilt is None or rebuilt < generated:
        return False
    for profile in _PROFILES:
        summary = _load_json(root / "data" / day / f"summary_{profile}.json")
        if not isinstance(summary, dict):
            return False
        for summary_key, index_key in (
            ("eligible_count", f"{profile}_eligible"),
            ("attempted_count", f"{profile}_attempted"),
            ("succeeded_count", f"{profile}_succeeded"),
            ("failed_count", f"{profile}_failed"),
        ):
            left = _int_field(summary, summary_key)
            right = row.get(index_key)
            if left is None or right != left:
                return False
    return True


def _read_day_index(root: Path, day: str) -> dict[str, Any] | None:
    """Copy the sqlite file before reading it so the live file gains no sidecar."""
    source = root / "data" / "cockpit.sqlite"
    if not source.is_file():
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="aion-index-") as tmp:
            dest = Path(tmp) / "cockpit.sqlite"
            shutil.copy2(source, dest)
            for suffix in ("-wal", "-shm"):
                side = Path(str(source) + suffix)
                if side.is_file():
                    shutil.copy2(side, Path(str(dest) + suffix))
            conn = sqlite3.connect(dest)
            try:
                conn.row_factory = sqlite3.Row
                found = conn.execute(
                    """
                    SELECT has_analysis_json, has_daily_inspection_html,
                           has_registration_xlsx, rebuilt_at,
                           basic_eligible, basic_attempted, basic_succeeded, basic_failed,
                           standard_eligible, standard_attempted,
                           standard_succeeded, standard_failed
                    FROM day_index WHERE day = ?
                    """,
                    (day,),
                ).fetchone()
            finally:
                conn.close()
    except (OSError, sqlite3.Error):
        return {"error": "index_unreadable"}
    if found is None:
        return None
    return {key: found[key] for key in found.keys()}


def _has_meta(root: Path, day: str, profile: str) -> bool:
    day_dir = root / "data" / day
    if not day_dir.is_dir():
        return False
    name = f"meta_{profile}.json"
    for child in day_dir.iterdir():
        if child.is_dir() and (child / name).is_file():
            return True
    return False


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None


def _int_field(payload: dict[str, Any], key: str) -> int | None:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _parse_ts(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def _mtime(path: Path) -> datetime:
    return datetime.fromtimestamp(path.stat().st_mtime).replace(microsecond=0)


def _bracket_stamp(line: str) -> datetime | None:
    if not line.startswith("[") or "]" not in line:
        return None
    return _parse_ts(line[1 : line.index("]")])
