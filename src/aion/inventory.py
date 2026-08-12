"""Load devices from docs/device-inventory.json (single source of truth)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class InventoryError(Exception):
    """Device inventory related errors (CLI exit code 2)."""


def load_inventory(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise InventoryError(f"Inventory file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise InventoryError(f"Inventory must be a JSON array: {path}")
    return data


def get_device(path: Path, device_id: str) -> dict[str, Any]:
    """Return a single device by id. Raises InventoryError if missing or disabled."""
    devices = load_inventory(path)
    match = next((d for d in devices if d.get("id") == device_id), None)
    if match is None:
        raise InventoryError(f"Device id not found in inventory: {device_id}")
    if not match.get("enabled", True):
        raise InventoryError(f"Device is disabled in inventory: {device_id}")
    required = ("management_ip", "username", "vendor", "ssh_port", "ssh_key")
    missing = [k for k in required if not match.get(k)]
    if missing:
        raise InventoryError(
            f"Device {device_id} missing required fields: {', '.join(missing)}"
        )
    return match


def resolve_device_ssh_key(device: dict[str, Any]) -> Path:
    """
    Resolve private key path from inventory field ``ssh_key`` only.

    Convention:
      - ``ssh_key`` is a filename only (e.g. ``nmclaw_rsa``), not an absolute path
      - Full path is always ``~/.ssh/<ssh_key>``
      - Missing / empty / path-like values raise InventoryError (CLI exit 2)
      - Missing file raises InventoryError (CLI exit 2)
    """
    device_id = device.get("id", "<unknown>")
    name = device.get("ssh_key")
    if name is None or not str(name).strip():
        raise InventoryError(
            f"Device {device_id} missing required field: ssh_key "
            f"(filename only under ~/.ssh, e.g. nmclaw_rsa or nmclaw_ecdsa)"
        )
    name = str(name).strip()
    # Filename only — reject path separators and parent refs
    if any(sep in name for sep in ("/", "\\")) or name in (".", ".."):
        raise InventoryError(
            f"Device {device_id} ssh_key must be a filename only, not a path: {name!r}"
        )
    key_path = Path.home() / ".ssh" / name
    if not key_path.is_file():
        raise InventoryError(
            f"Device {device_id} SSH private key not found: {key_path} "
            f"(inventory ssh_key={name!r})"
        )
    return key_path
