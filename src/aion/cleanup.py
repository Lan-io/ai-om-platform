"""Retention cleanup for raw/data/backups/logs/reports. No model, no new deps.

Deletes only dated day directories (YYYY-MM-DD) or logs files whose names
contain a YYYY-MM-DD stamp. Never removes .gitkeep. Never removes the
date-ref day even when a retain value is 0.

GFS monthly snapshots are not implemented (day-count policy only).
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from aion.config import ConfigError, load_settings, resolve_data_root

# Default keep window in days (inclusive of date-ref via age >= retain).
DEFAULT_RETENTION_DAYS: dict[str, int] = {
    "raw": 30,
    "data": 90,
    "backups": 180,
    "logs": 90,
    "reports": 365,
}

_SETTINGS_KEY: dict[str, str] = {
    "raw": "raw_days",
    "data": "data_days",
    "backups": "backups_days",
    "logs": "logs_days",
    "reports": "reports_days",
}

_DATE_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATE_IN_NAME_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")

# Day-directory trees (conventions.md).
_DIR_TARGETS = ("raw", "data", "backups", "reports")
# Dated filenames (and YYYY-MM-DD dirs if present).
_FILE_TARGETS = ("logs",)


class CleanupError(Exception):
    """Parameter or config error (CLI exit 2)."""


@dataclass(frozen=True)
class CleanupItem:
    path: Path
    target: str
    item_date: date
    age_days: int
    retain_days: int


def parse_iso_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise CleanupError(f"Invalid date {value!r}, expected YYYY-MM-DD") from exc


def is_protected_day(item_date: date, date_ref: date) -> bool:
    """date-ref day and future labels are never deleted."""
    return item_date >= date_ref


def is_expired(item_date: date, date_ref: date, retain_days: int) -> bool:
    if is_protected_day(item_date, date_ref):
        return False
    days = int(retain_days)
    if days < 0:
        days = 0
    return (date_ref - item_date).days >= days


def resolve_retention(settings: dict[str, Any] | None) -> dict[str, int]:
    """Merge settings['retention'] onto code defaults. Invalid values raise."""
    out = dict(DEFAULT_RETENTION_DAYS)
    if not settings:
        return out
    section = settings.get("retention")
    if section is None:
        return out
    if not isinstance(section, dict):
        raise CleanupError("settings retention must be a mapping")
    for target, key in _SETTINGS_KEY.items():
        if key in section:
            raw = section[key]
        elif target in section:
            raw = section[target]
        else:
            continue
        out[target] = _as_retain_days(raw, key)
    return out


def _as_retain_days(raw: Any, key: str) -> int:
    if isinstance(raw, bool) or raw is None:
        raise CleanupError(f"retention.{key} must be a non-negative integer, got {raw!r}")
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, float) and raw.is_integer():
        value = int(raw)
    elif isinstance(raw, str) and re.fullmatch(r"\d+", raw.strip()):
        value = int(raw.strip())
    else:
        raise CleanupError(f"retention.{key} must be a non-negative integer, got {raw!r}")
    if value < 0:
        raise CleanupError(f"retention.{key} must be >= 0, got {value}")
    return value


def _parse_dir_date(name: str) -> date | None:
    if not _DATE_DIR_RE.match(name):
        return None
    try:
        return parse_iso_date(name)
    except CleanupError:
        return None


def _parse_name_date(name: str) -> date | None:
    match = _DATE_IN_NAME_RE.search(name)
    if not match:
        return None
    try:
        return parse_iso_date(match.group(1))
    except CleanupError:
        return None


def iter_candidates(root: Path, target: str) -> Iterable[tuple[Path, date]]:
    base = root / target
    if not base.is_dir():
        return
    if target in _DIR_TARGETS:
        for child in sorted(base.iterdir(), key=lambda p: p.name):
            if child.name == ".gitkeep":
                continue
            if not child.is_dir():
                continue
            item_date = _parse_dir_date(child.name)
            if item_date is None:
                continue
            yield child, item_date
        return
    # logs: dated files, plus YYYY-MM-DD directories if any
    for child in sorted(base.iterdir(), key=lambda p: p.name):
        if child.name == ".gitkeep":
            continue
        if child.is_dir():
            item_date = _parse_dir_date(child.name)
            if item_date is not None:
                yield child, item_date
            continue
        if not child.is_file():
            continue
        item_date = _parse_name_date(child.name)
        if item_date is None:
            continue
        yield child, item_date


def collect_expired(
    root: Path,
    *,
    date_ref: date,
    retention: dict[str, int],
) -> list[CleanupItem]:
    found: list[CleanupItem] = []
    for target, retain_days in retention.items():
        for path, item_date in iter_candidates(root, target):
            if not is_expired(item_date, date_ref, retain_days):
                continue
            found.append(
                CleanupItem(
                    path=path,
                    target=target,
                    item_date=item_date,
                    age_days=(date_ref - item_date).days,
                    retain_days=retain_days,
                )
            )
    return found


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def apply_cleanup(
    items: list[CleanupItem],
    *,
    root: Path,
    dry_run: bool,
) -> list[Path]:
    removed, _failed = _apply_cleanup(items, root=root, dry_run=dry_run)
    return removed


def _apply_cleanup(
    items: list[CleanupItem],
    *,
    root: Path,
    dry_run: bool,
) -> tuple[list[Path], list[Path]]:
    """Delete each item on its own (LAN-172).

    One path that cannot be removed (a file held open, a permission error) used
    to raise out of the loop and leave every later expired directory in place.
    Now it is reported and the rest of the run continues; the caller exits 1.
    """
    removed: list[Path] = []
    failed: list[Path] = []
    for item in items:
        label = _rel(root, item.path)
        if dry_run:
            print(
                f"[dry-run] {label} age={item.age_days}d retain={item.retain_days}d"
            )
            continue
        try:
            if item.path.is_dir():
                shutil.rmtree(item.path)
            else:
                item.path.unlink()
        except OSError as exc:
            print(f"[error] {label} not deleted: {exc}", file=sys.stderr)
            failed.append(item.path)
            continue
        print(f"[delete] {label} age={item.age_days}d retain={item.retain_days}d")
        removed.append(item.path)
    return removed, failed


def run_cleanup(
    *,
    root: Path,
    date_ref: date,
    retention: dict[str, int],
    dry_run: bool,
) -> dict[str, Any]:
    items = collect_expired(root, date_ref=date_ref, retention=retention)
    removed, failed = _apply_cleanup(items, root=root, dry_run=dry_run)
    mode = "dry-run" if dry_run else "delete"
    print(
        f"[summary] mode={mode} date-ref={date_ref.isoformat()} "
        f"candidates={len(items)} deleted={0 if dry_run else len(removed)} failed={len(failed)}"
    )
    return {
        "mode": mode,
        "date_ref": date_ref.isoformat(),
        "candidates": items,
        "deleted": removed,
        "failed": failed,
    }


def _parse_cli_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Delete expired raw/data/backups/logs/reports by day. "
            "Does not call a model. Does not collect."
        ),
        epilog=(
            "Exit codes: 0 = success (including dry-run); "
            "1 = some expired paths could not be deleted (the rest were); "
            "2 = invalid arguments or settings (including a --date-ref after today). "
            "Only YYYY-MM-DD directories (or dated log filenames) are removed. "
            ".gitkeep and the --date-ref day are never deleted. "
            "Policy is day-count only (no GFS monthly snapshots)."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print paths that would be deleted; do not delete",
    )
    parser.add_argument(
        "--date-ref",
        type=_parse_cli_date,
        default=None,
        help="Reference day YYYY-MM-DD (default: today)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Data-tree root containing raw/ data/ backups/ logs/ reports/",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help=(
            "settings.yaml path (default: program-root config/settings.yaml; "
            "with --root: <root>/config/settings.yaml if present, else built-in retention defaults)"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code in (0, 2):
            return int(code or 0)
        return 2

    # LAN-172: a future --date-ref ages today's directories past their retention.
    if args.date_ref is not None and args.date_ref > date.today():
        print(f"[error] --date-ref {args.date_ref.isoformat()} is after today", file=sys.stderr)
        return 2

    if args.root is not None:
        root = args.root.resolve()
        if not root.is_dir():
            print(f"[error] --root is not a directory: {root}", file=sys.stderr)
            return 2
        config_path = args.config
        if config_path is not None:
            config_path = config_path.resolve()
            if not config_path.is_file():
                print(f"[error] --config not found: {config_path}", file=sys.stderr)
                return 2
        else:
            candidate = root / "config" / "settings.yaml"
            config_path = candidate if candidate.is_file() else None
        try:
            settings = load_settings(config_path) if config_path is not None else {}
            # load_settings(None) would read the live project file; empty dict → defaults.
            if config_path is None:
                retention = dict(DEFAULT_RETENTION_DAYS)
            else:
                retention = resolve_retention(settings)
            date_ref = args.date_ref or date.today()
            result = run_cleanup(
                root=root,
                date_ref=date_ref,
                retention=retention,
                dry_run=bool(args.dry_run),
            )
        except (CleanupError, ConfigError) as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2
        return 1 if result["failed"] else 0

    config_path = args.config
    if config_path is not None:
        config_path = config_path.resolve()
        if not config_path.is_file():
            print(f"[error] --config not found: {config_path}", file=sys.stderr)
            return 2
    try:
        settings = load_settings(config_path)
        root = resolve_data_root(settings)
        retention = resolve_retention(settings)
        date_ref = args.date_ref or date.today()
        result = run_cleanup(
            root=root,
            date_ref=date_ref,
            retention=retention,
            dry_run=bool(args.dry_run),
        )
    except (CleanupError, ConfigError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    return 1 if result["failed"] else 0
