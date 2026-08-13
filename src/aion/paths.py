"""Path helpers following docs/conventions.md (date-first + device id)."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from aion.config import PROJECT_ROOT


def collection_date(day: date | None = None) -> str:
    """Return YYYY-MM-DD for collection directory names."""
    d = day or date.today()
    return d.isoformat()


def raw_device_dir(device_id: str, day: date | None = None, root: Path | None = None) -> Path:
    """raw/YYYY-MM-DD/<device-id>/"""
    base = root or PROJECT_ROOT
    return base / "raw" / collection_date(day) / device_id


def data_day_dir(day: date | None = None, root: Path | None = None) -> Path:
    """data/YYYY-MM-DD/ (holds optional summary.json)."""
    base = root or PROJECT_ROOT
    return base / "data" / collection_date(day)


def data_device_dir(device_id: str, day: date | None = None, root: Path | None = None) -> Path:
    """data/YYYY-MM-DD/<device-id>/"""
    return data_day_dir(day, root) / device_id


def backups_device_file(
    device_id: str, day: date | None = None, root: Path | None = None
) -> Path:
    """backups/YYYY-MM-DD/<device-id>.cfg"""
    base = root or PROJECT_ROOT
    return base / "backups" / collection_date(day) / f"{device_id}.cfg"


def command_to_filename(command: str) -> str:
    """Map a CLI command to a safe raw filename stem + .txt."""
    name = command.strip().lower()
    for ch in (" ", "/", "\\", ":", "*", "?", '"', "<", ">", "|"):
        name = name.replace(ch, "_")
    while "__" in name:
        name = name.replace("__", "_")
    return f"{name.strip('_')}.txt"
