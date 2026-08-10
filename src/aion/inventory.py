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
    required = ("management_ip", "username", "vendor", "ssh_port")
    missing = [k for k in required if k not in match]
    if missing:
        raise InventoryError(
            f"Device {device_id} missing required fields: {', '.join(missing)}"
        )
    return match
