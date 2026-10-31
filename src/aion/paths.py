"""Path helpers following docs/conventions.md (date-first + device id)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from aion.config import resolve_data_root


def collection_date(day: date | None = None) -> str:
    """Return YYYY-MM-DD for collection directory names."""
    d = day or date.today()
    return d.isoformat()


def _data_base(root: Path | None) -> Path:
    """Default root is the resolved data root, not the program root."""
    return root if root is not None else resolve_data_root()


def raw_device_dir(device_id: str, day: date | None = None, root: Path | None = None) -> Path:
    """raw/YYYY-MM-DD/<device-id>/"""
    return _data_base(root) / "raw" / collection_date(day) / device_id


def data_day_dir(day: date | None = None, root: Path | None = None) -> Path:
    """data/YYYY-MM-DD/ (holds optional summary.json)."""
    return _data_base(root) / "data" / collection_date(day)


def data_device_dir(device_id: str, day: date | None = None, root: Path | None = None) -> Path:
    """data/YYYY-MM-DD/<device-id>/"""
    return data_day_dir(day, root) / device_id


def meta_profile_file(
    device_id: str,
    profile: str,
    day: date | None = None,
    root: Path | None = None,
) -> Path:
    """data/YYYY-MM-DD/<device-id>/meta_<profile>.json (source of truth)."""
    return data_device_dir(device_id, day, root) / f"meta_{profile}.json"


def summary_profile_file(
    profile: str,
    day: date | None = None,
    root: Path | None = None,
) -> Path:
    """data/YYYY-MM-DD/summary_<profile>.json (source of truth)."""
    return data_day_dir(day, root) / f"summary_{profile}.json"


def backups_device_file(
    device_id: str, day: date | None = None, root: Path | None = None
) -> Path:
    """backups/YYYY-MM-DD/<device-id>.cfg"""
    return _data_base(root) / "backups" / collection_date(day) / f"{device_id}.cfg"


def reports_day_dir(day: date | None = None, root: Path | None = None) -> Path:
    """reports/YYYY-MM-DD/"""
    return _data_base(root) / "reports" / collection_date(day)


def daily_inspection_file(day: date | None = None, root: Path | None = None) -> Path:
    """reports/YYYY-MM-DD/daily_inspection.md (optional debug)."""
    return reports_day_dir(day, root) / "daily_inspection.md"


def daily_inspection_html_file(day: date | None = None, root: Path | None = None) -> Path:
    """reports/YYYY-MM-DD/daily_inspection.html (formal report)."""
    return reports_day_dir(day, root) / "daily_inspection.html"


def daily_analysis_file(day: date | None = None, root: Path | None = None) -> Path:
    """reports/YYYY-MM-DD/analysis.json"""
    return reports_day_dir(day, root) / "analysis.json"


def registration_xlsx_file(day: date | None = None, root: Path | None = None) -> Path:
    """reports/YYYY-MM-DD/registration.xlsx (device register)."""
    return reports_day_dir(day, root) / "registration.xlsx"


def cockpit_index_file(root: Path | None = None) -> Path:
    """data/cockpit.sqlite — derived cockpit index, not a source of truth."""
    return _data_base(root) / "data" / "cockpit.sqlite"


DEMO_MANIFEST = "DEMO_MANIFEST.json"


def demo_manifest_file(root: Path) -> Path:
    """<root>/DEMO_MANIFEST.json — marks a sanitized demo data root (LAN-155)."""
    return root / DEMO_MANIFEST


def is_demo_root(root: Path) -> bool:
    return demo_manifest_file(root).exists()


def read_demo_manifest(root: Path) -> dict[str, Any] | None:
    """The demo manifest of a data root, or None for a normal data root.

    A broken manifest still marks the root as a demo, so callers never fall back
    to the program root's real inventory.
    """
    path = demo_manifest_file(root)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"dataset": "demo", "sanitized": True, "manifest_error": True}
    return payload if isinstance(payload, dict) else {"dataset": "demo", "sanitized": True}


def command_to_filename(command: str) -> str:
    """Map a CLI command to a safe raw filename stem + .txt."""
    name = command.strip().lower()
    for ch in (" ", "/", "\\", ":", "*", "?", '"', "<", ">", "|"):
        name = name.replace(ch, "_")
    while "__" in name:
        name = name.replace("__", "_")
    return f"{name.strip('_')}.txt"
