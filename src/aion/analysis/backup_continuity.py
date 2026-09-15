"""Compare today's device .cfg with the previous backup day.

Statuses: 有备份 / 缺当日 / 与上次相同 / 有变更.
Short summaries only — never store a full unified diff.
Does not change backup-missing risk scores.
"""

from __future__ import annotations

import difflib
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.paths import backups_device_file

STATUS_MISSING = "missing_today"
STATUS_PRESENT = "present"
STATUS_UNCHANGED = "unchanged"
STATUS_CHANGED = "changed"
STATUS_NA = "not_applicable"

STATUS_LABELS = {
    STATUS_MISSING: "缺当日",
    STATUS_PRESENT: "有备份",
    STATUS_UNCHANGED: "与上次相同",
    STATUS_CHANGED: "有变更",
    STATUS_NA: "—",
}

_SUMMARY_MAX = 80
_SNIPPET_MAX = 40


def _parse_day_dir(name: str) -> date | None:
    try:
        return datetime.strptime(name, "%Y-%m-%d").date()
    except ValueError:
        return None


def list_backup_dates_before(root: Path, before: date) -> list[date]:
    """ISO date dirs under backups/ strictly older than ``before``, newest first."""
    base = root / "backups"
    if not base.is_dir():
        return []
    found: list[date] = []
    try:
        names = [p.name for p in base.iterdir() if p.is_dir()]
    except OSError:
        return []
    for name in names:
        parsed = _parse_day_dir(name)
        if parsed is not None and parsed < before:
            found.append(parsed)
    found.sort(reverse=True)
    return found


def _cfg_nonempty(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _read_cfg_text(path: Path) -> str | None:
    if not _cfg_nonempty(path):
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    text = raw.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def find_previous_cfg(
    device_id: str,
    *,
    root: Path,
    dated_dirs: list[date],
) -> tuple[date, Path] | None:
    """First older backup day that has a non-empty ``<id>.cfg``."""
    for prev in dated_dirs:
        path = backups_device_file(device_id, prev, root)
        if _cfg_nonempty(path):
            return prev, path
    return None


def _clip(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1] + "…"


def short_change_summary(prev_text: str, curr_text: str, prev_day: date) -> str:
    prev_lines = prev_text.splitlines()
    curr_lines = curr_text.splitlines()
    added = 0
    removed = 0
    snippet = ""
    matcher = difflib.SequenceMatcher(a=prev_lines, b=curr_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag in ("replace", "delete"):
            removed += i2 - i1
            if not snippet and i1 < len(prev_lines):
                snippet = prev_lines[i1]
        if tag in ("replace", "insert"):
            added += j2 - j1
            if j1 < len(curr_lines) and (not snippet or tag == "replace"):
                snippet = curr_lines[j1]
    parts = [f"较 {prev_day.isoformat()}：+{added}/-{removed} 行"]
    if snippet.strip():
        parts.append(_clip(snippet, _SNIPPET_MAX))
    return _clip("；".join(parts), _SUMMARY_MAX)


def assess_device(
    record: Any,
    *,
    day: date,
    root: Path,
    dated_dirs: list[date],
) -> None:
    """Fill ``backup_status`` / previous date / short summary on ``record``."""
    record.backup_previous_date = None
    record.backup_change_summary = ""
    if not record.backup_applicable:
        record.backup_status = STATUS_NA
        return
    if not record.backup_present:
        record.backup_status = STATUS_MISSING
        return

    today_path = backups_device_file(record.device_id, day, root)
    today_text = _read_cfg_text(today_path)
    if today_text is None:
        record.backup_status = STATUS_PRESENT
        return

    previous = find_previous_cfg(record.device_id, root=root, dated_dirs=dated_dirs)
    if previous is None:
        record.backup_status = STATUS_PRESENT
        return
    prev_day, prev_path = previous
    record.backup_previous_date = prev_day.isoformat()
    prev_text = _read_cfg_text(prev_path)
    if prev_text is None:
        record.backup_status = STATUS_PRESENT
        record.backup_previous_date = None
        return
    if prev_text == today_text:
        record.backup_status = STATUS_UNCHANGED
        return
    record.backup_status = STATUS_CHANGED
    record.backup_change_summary = short_change_summary(prev_text, today_text, prev_day)


def apply_backup_continuity(
    devices: list[Any], *, day: date, root: Path
) -> None:
    dated_dirs = list_backup_dates_before(root, day)
    for record in devices:
        assess_device(record, day=day, root=root, dated_dirs=dated_dirs)


def status_label(status: str) -> str:
    return STATUS_LABELS.get(status, status or "—")
