"""Load collector settings from YAML (timeouts, retries, paths — not SSH keys)."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

# Program root (repo): src/aion/config.py -> src/aion -> src -> project
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT_ENV = "AION_DATA_ROOT"

_SSH_NUMBER_KEYS = (
    "connect_timeout",
    "banner_timeout",
    "auth_timeout",
    "command_timeout",
    "config_command_timeout",
    "max_retries",
    "retry_interval",
    "max_more_pages",
)
_SSH_INT_KEYS = frozenset({"max_retries", "max_more_pages"})
_RETENTION_KEYS = (
    "raw_days",
    "data_days",
    "backups_days",
    "logs_days",
    "reports_days",
)


class ConfigError(Exception):
    """Settings / --config errors (CLI exit code 2)."""


def _as_number(raw: Any, name: str, path: Path, *, integer: bool = False) -> int | float:
    if isinstance(raw, bool) or raw is None:
        raise ConfigError(f"settings {name} must be a number, got {raw!r}: {path}")
    if isinstance(raw, int):
        value: int | float = raw
    elif isinstance(raw, float):
        if integer and not raw.is_integer():
            raise ConfigError(
                f"settings {name} must be an integer, got {raw!r}: {path}"
            )
        value = int(raw) if integer else raw
    elif isinstance(raw, str) and re.fullmatch(r"-?\d+(\.\d+)?", raw.strip()):
        text = raw.strip()
        if integer:
            if "." in text:
                as_float = float(text)
                if not as_float.is_integer():
                    raise ConfigError(
                        f"settings {name} must be an integer, got {raw!r}: {path}"
                    )
                value = int(as_float)
            else:
                value = int(text)
        else:
            value = float(text) if "." in text else int(text)
    else:
        raise ConfigError(f"settings {name} must be a number, got {raw!r}: {path}")
    return value


def _as_non_neg_int(raw: Any, name: str, path: Path) -> int:
    value = _as_number(raw, name, path, integer=True)
    as_int = int(value)
    if as_int < 0:
        raise ConfigError(f"settings {name} must be >= 0, got {as_int}: {path}")
    return as_int


def _validate_settings(settings: dict[str, Any], path: Path) -> None:
    ssh = settings.get("ssh")
    if ssh is not None and not isinstance(ssh, dict):
        raise ConfigError(f"settings ssh must be a mapping: {path}")
    if isinstance(ssh, dict):
        for key in _SSH_NUMBER_KEYS:
            if key not in ssh:
                continue
            integer = key in _SSH_INT_KEYS
            ssh[key] = _as_number(ssh[key], f"ssh.{key}", path, integer=integer)
            # LAN-172: a zero or negative timeout made every read fail at once; a
            # negative count or interval is never meant.
            if key.endswith("_timeout") and ssh[key] <= 0:
                raise ConfigError(f"settings ssh.{key} must be > 0, got {ssh[key]!r}: {path}")
            if ssh[key] < 0:
                raise ConfigError(f"settings ssh.{key} must be >= 0, got {ssh[key]!r}: {path}")
        if "allow_legacy_algorithms" in ssh and not isinstance(
            ssh["allow_legacy_algorithms"], bool
        ):
            raise ConfigError(
                "settings ssh.allow_legacy_algorithms must be a boolean, "
                f"got {ssh['allow_legacy_algorithms']!r}: {path}"
            )

    retention = settings.get("retention")
    if retention is not None and not isinstance(retention, dict):
        raise ConfigError(f"settings retention must be a mapping: {path}")
    if isinstance(retention, dict):
        for key in _RETENTION_KEYS:
            if key in retention:
                retention[key] = _as_non_neg_int(
                    retention[key], f"retention.{key}", path
                )

    paths = settings.get("paths")
    if paths is not None and not isinstance(paths, dict):
        raise ConfigError(f"settings paths must be a mapping: {path}")
    if isinstance(paths, dict) and "inventory" in paths:
        inv = paths["inventory"]
        if not isinstance(inv, str) or not inv.strip():
            raise ConfigError(
                f"settings paths.inventory must be a non-empty string: {path}"
            )
    if isinstance(paths, dict) and "data_root" in paths:
        raw_root = paths["data_root"]
        if raw_root is None:
            paths["data_root"] = ""
        elif not isinstance(raw_root, str):
            raise ConfigError(
                "settings paths.data_root must be a string, "
                f"got {raw_root!r}: {path}"
            )

    license_cfg = settings.get("license")
    if license_cfg is None:
        settings["license"] = {"required": False}
    elif not isinstance(license_cfg, dict):
        raise ConfigError(f"settings license must be a mapping: {path}")
    elif "required" not in license_cfg:
        license_cfg["required"] = False
    elif not isinstance(license_cfg["required"], bool):
        raise ConfigError(
            "settings license.required must be a boolean, "
            f"got {license_cfg['required']!r}: {path}"
        )

    from aion.thresholds import get_thresholds

    settings["thresholds"] = get_thresholds(settings, source=path).as_settings_map()


def _default_settings() -> dict[str, Any]:
    return {
        "ssh": {
            # Deprecated: private keys come from inventory.ssh_key only.
            # Kept for backward-compatible YAML merge; ignored by collectors.
            "private_key_path": "",
            "connect_timeout": 20,
            "banner_timeout": 20,
            "auth_timeout": 20,
            "command_timeout": 60,
            "config_command_timeout": 300,
            "max_retries": 3,
            "retry_interval": 2,
            "max_more_pages": 5000,
            "allow_legacy_algorithms": True,
            "known_hosts": "~/.ssh/known_hosts",
        },
        "paths": {
            "inventory": "docs/device-inventory.json",
            # Empty = program root (repo). Non-empty = data root (LAN-72).
            "data_root": "",
        },
        # Day-count retention for cleanup_old_data.py (no GFS snapshots).
        "retention": {
            "raw_days": 30,
            "data_days": 90,
            "backups_days": 180,
            "logs_days": 90,
            "reports_days": 365,
        },
        # Report / registration thresholds (defaults = former risk_engine constants).
        "thresholds": {
            "cpu_p3_percent": 80,
            "cpu_p2_percent": 90,
            "mem_p3_percent": 80,
            "mem_p2_percent": 90,
            "temp_abnormal_c": 70,
        },
        # Offline license hook (LAN-74). false = current live-collector behaviour.
        "license": {
            "required": False,
        },
    }


def load_settings(config_path: Path | None = None) -> dict[str, Any]:
    """Load settings from YAML file; missing default file yields defaults.

    An explicit ``config_path`` that does not exist, YAML syntax errors, and
    illegal ``ssh`` / ``retention`` / ``thresholds`` / ``paths.data_root`` /
    ``license.required`` types raise ``ConfigError`` (CLI exit 2).

    SSH private keys are NOT configured here. Each device must declare
    ``ssh_key`` (filename under ``~/.ssh/``) in ``docs/device-inventory.json``.
    """
    defaults = _default_settings()

    if config_path is None:
        path = PROJECT_ROOT / "config" / "settings.yaml"
        if not path.is_file():
            return defaults
    else:
        path = config_path
        if not path.is_file():
            raise ConfigError(f"Config file not found: {path}")

    try:
        with path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in settings: {path} ({exc})") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"Settings file is not valid UTF-8: {path} ({exc})") from exc
    except OSError as exc:
        raise ConfigError(f"Cannot read settings: {path} ({exc})") from exc

    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise ConfigError(f"Invalid settings file (expected mapping): {path}")

    for key, value in loaded.items():
        # LAN-172: "ssh:" / "paths:" with every child commented out loads as None.
        # Keep the defaults instead of replacing the section with None.
        if value is None and isinstance(defaults.get(key), dict):
            continue
        if isinstance(value, dict) and isinstance(defaults.get(key), dict):
            merged = dict(defaults[key])
            merged.update(value)
            defaults[key] = merged
        else:
            defaults[key] = value

    _validate_settings(defaults, path)
    return defaults


def _expand_data_root(value: str, program_root: Path) -> Path:
    """Absolute as-is; relative paths expand against the program root."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = program_root / path
    return path


def resolve_data_root(
    settings: dict[str, Any] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    program_root: Path | None = None,
) -> Path:
    """Single data-root resolver (LAN-72).

    Order: non-empty ``AION_DATA_ROOT`` → non-empty ``paths.data_root`` →
    program root. Empty string / missing key = unconfigured. Illegal types
    raise ``ConfigError`` (CLI exit 2). Relative paths are relative to the
    program root. Do not hard-code drive letters.
    """
    base = (program_root or PROJECT_ROOT).resolve()
    envmap: Mapping[str, str] = os.environ if environ is None else environ
    raw_env = envmap.get(DATA_ROOT_ENV, "")
    if isinstance(raw_env, str) and raw_env.strip():
        return _expand_data_root(raw_env.strip(), base)

    cfg = settings if settings is not None else load_settings()
    paths = cfg.get("paths")
    if paths is None:
        return base
    if not isinstance(paths, dict):
        raise ConfigError("settings paths must be a mapping")
    if "data_root" not in paths:
        return base
    raw = paths["data_root"]
    if raw is None:
        return base
    if not isinstance(raw, str):
        raise ConfigError(
            f"settings paths.data_root must be a string, got {raw!r}"
        )
    if not raw.strip():
        return base
    return _expand_data_root(raw.strip(), base)


def known_hosts_path(settings: dict[str, Any]) -> Path:
    """OpenSSH known_hosts path from settings; default ~/.ssh/known_hosts."""
    raw = (settings.get("ssh") or {}).get("known_hosts", "")
    text = str(raw or "").strip()
    if not text:
        return Path.home() / ".ssh" / "known_hosts"
    path = Path(text).expanduser()
    # LAN-172: relative to the program root, like paths.data_root, not to whatever
    # directory a manual run starts in.
    return path if path.is_absolute() else PROJECT_ROOT / path


def inventory_path(settings: dict[str, Any], override: Path | None = None) -> Path:
    if override is not None:
        return override if override.is_absolute() else PROJECT_ROOT / override
    rel = settings.get("paths", {}).get("inventory", "docs/device-inventory.json")
    path = Path(rel)
    return path if path.is_absolute() else PROJECT_ROOT / path
