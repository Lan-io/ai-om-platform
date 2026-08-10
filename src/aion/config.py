"""Load collector settings from YAML and environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

# Project root: src/aion/config.py -> src/aion -> src -> project
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _default_key_candidates() -> list[Path]:
    home = Path.home()
    ssh_dir = home / ".ssh"
    # Prefer device ops keys first (see ~/.ssh/config IdentityFile for nmclaw).
    return [
        ssh_dir / "nmclaw_ecdsa",
        ssh_dir / "nmclaw_rsa",
        ssh_dir / "id_ed25519_ai_om_platform",
        ssh_dir / "id_ed25519",
        ssh_dir / "id_rsa",
    ]


def resolve_private_key_path(configured: str | None = None) -> Path | None:
    """
    Resolve SSH private key path.

    Priority:
      1. AION_SSH_KEY environment variable
      2. configured path from settings.yaml
      3. well-known fallback candidates under ~/.ssh
    """
    env_key = os.environ.get("AION_SSH_KEY", "").strip()
    if env_key:
        path = Path(env_key).expanduser()
        if path.is_file():
            return path
        raise FileNotFoundError(f"AION_SSH_KEY points to missing file: {path}")

    if configured and str(configured).strip():
        path = Path(str(configured).strip()).expanduser()
        if path.is_file():
            return path
        raise FileNotFoundError(f"ssh.private_key_path points to missing file: {path}")

    for candidate in _default_key_candidates():
        if candidate.is_file():
            return candidate
    return None


def load_settings(config_path: Path | None = None) -> dict[str, Any]:
    """Load settings from YAML file; missing file yields defaults."""
    defaults: dict[str, Any] = {
        "ssh": {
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
        },
        "paths": {
            "inventory": "docs/device-inventory.json",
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


def inventory_path(settings: dict[str, Any], override: Path | None = None) -> Path:
    if override is not None:
        return override if override.is_absolute() else PROJECT_ROOT / override
    rel = settings.get("paths", {}).get("inventory", "docs/device-inventory.json")
    path = Path(rel)
    return path if path.is_absolute() else PROJECT_ROOT / path
