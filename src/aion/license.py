"""Offline license hook (LAN-74). File at program-root config/license.json.

Not a product: no online activation, no hardware binding, no signatures.
Default ``license.required=false`` keeps current collector behaviour.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.config import PROJECT_ROOT, ConfigError

_EXPIRES_FORMAT = "%Y-%m-%d"


@dataclass(frozen=True)
class LicenseCheck:
    """Result of ``evaluate_license``. ``reason`` is empty when allowed."""

    allowed: bool
    reason: str = ""


def license_file_path(program_root: Path | None = None) -> Path:
    """Program-root ``config/license.json`` (never under the data root)."""
    base = program_root if program_root is not None else PROJECT_ROOT
    return base / "config" / "license.json"


def license_required(settings: Mapping[str, Any] | None) -> bool:
    """Read ``license.required``; missing → False. Non-bool → ConfigError."""
    if not settings:
        return False
    block = settings.get("license")
    if block is None:
        return False
    if not isinstance(block, dict):
        raise ConfigError("settings license must be a mapping")
    if "required" not in block:
        return False
    value = block["required"]
    if not isinstance(value, bool):
        raise ConfigError(
            f"settings license.required must be a boolean, got {value!r}"
        )
    return value


def evaluate_license(
    *,
    required: bool = False,
    license_file: Path | None = None,
    today: date | None = None,
) -> LicenseCheck:
    """Decide whether the offline license allows this process to continue.

    * ``required=false`` and no file → allow (live collectors today)
    * ``required=false`` and file present → still check structure and expiry
    * ``required=true`` and missing / illegal / expired → deny
    * ``expires >=`` local calendar date (same ``date.today()`` as daily inspect)
    """
    if not isinstance(required, bool):
        return LicenseCheck(
            False,
            f"settings license.required must be a boolean, got {required!r}",
        )
    path = license_file if license_file is not None else license_file_path()
    day = today if today is not None else date.today()
    exists = path.exists()
    if not exists:
        if required:
            return LicenseCheck(
                False,
                f"license file not found: {path} (license.required=true)",
            )
        return LicenseCheck(True)
    if not path.is_file():
        return LicenseCheck(False, f"license path is not a file: {path}")
    return _check_license_file(path, day)


def enforce_license(
    settings: Mapping[str, Any] | None = None,
    *,
    license_file: Path | None = None,
    today: date | None = None,
    program_root: Path | None = None,
) -> None:
    """Raise ``ConfigError`` when the offline license check fails."""
    required = license_required(settings)
    path = (
        license_file
        if license_file is not None
        else license_file_path(program_root)
    )
    check = evaluate_license(required=required, license_file=path, today=today)
    if not check.allowed:
        raise ConfigError(check.reason)


def _check_license_file(path: Path, today: date) -> LicenseCheck:
    try:
        raw = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return LicenseCheck(
            False, f"license file is not valid UTF-8: {path} ({exc})"
        )
    except OSError as exc:
        return LicenseCheck(False, f"cannot read license file: {path} ({exc})")

    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError as exc:
        return LicenseCheck(
            False, f"license file is not valid JSON: {path} ({exc})"
        )

    if not isinstance(loaded, dict):
        return LicenseCheck(False, f"license file must be a JSON object: {path}")

    issued_to = loaded.get("issued_to")
    if not isinstance(issued_to, str) or not issued_to.strip():
        return LicenseCheck(
            False, f"license issued_to must be a non-empty string: {path}"
        )

    expires_raw = loaded.get("expires")
    expires = _parse_expires(expires_raw)
    if expires is None:
        return LicenseCheck(
            False, f"license expires must be YYYY-MM-DD: {path}"
        )

    if "note" in loaded and not isinstance(loaded.get("note"), str):
        return LicenseCheck(False, f"license note must be a string: {path}")

    if expires < today:
        return LicenseCheck(
            False,
            f"license expired on {expires.isoformat()} (today is {today.isoformat()}): {path}",
        )
    return LicenseCheck(True)


def _parse_expires(raw: Any) -> date | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    try:
        parsed = datetime.strptime(text, _EXPIRES_FORMAT).date()
    except ValueError:
        return None
    if parsed.isoformat() != text:
        return None
    return parsed
