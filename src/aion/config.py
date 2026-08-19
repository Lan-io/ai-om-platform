"""Load collector settings from YAML (timeouts, retries, paths — not SSH keys)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Project root: src/aion/config.py -> src/aion -> src -> project
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_settings(config_path: Path | None = None) -> dict[str, Any]:
    """Load settings from YAML file; missing file yields defaults.

    SSH private keys are NOT configured here. Each device must declare
    ``ssh_key`` (filename under ``~/.ssh/``) in ``docs/device-inventory.json``.
    """
    defaults: dict[str, Any] = {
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
        },
        # Day-count retention for cleanup_old_data.py (no GFS snapshots).
        "retention": {
            "raw_days": 30,
            "data_days": 90,
            "backups_days": 180,
            "logs_days": 90,
            "reports_days": 365,
        },
    }

    path = config_path
    if path is None:
        path = PROJECT_ROOT / "config" / "settings.yaml"

    if path.is_file():
        with path.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh) or {}
        if not isinstance(loaded, dict):
            raise ValueError(f"Invalid settings file (expected mapping): {path}")
        # shallow-merge top-level sections
        for key, value in loaded.items():
            if isinstance(value, dict) and isinstance(defaults.get(key), dict):
                merged = dict(defaults[key])
                merged.update(value)
                defaults[key] = merged
            else:
                defaults[key] = value

    return defaults


def known_hosts_path(settings: dict[str, Any]) -> Path:
    """OpenSSH known_hosts path from settings; default ~/.ssh/known_hosts."""
    raw = (settings.get("ssh") or {}).get("known_hosts", "")
    text = str(raw or "").strip()
    if not text:
        return Path.home() / ".ssh" / "known_hosts"
    return Path(text).expanduser()


def inventory_path(settings: dict[str, Any], override: Path | None = None) -> Path:
    if override is not None:
        return override if override.is_absolute() else PROJECT_ROOT / override
    rel = settings.get("paths", {}).get("inventory", "docs/device-inventory.json")
    path = Path(rel)
    return path if path.is_absolute() else PROJECT_ROOT / path
