"""Load devices from docs/device-inventory.json (single source of truth)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# Device directory names use this id; reject path traversal and odd characters.
_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


class InventoryError(Exception):
    """Device inventory related errors (CLI exit code 2)."""


def load_inventory(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise InventoryError(f"Inventory file not found: {path}")
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise InventoryError(
            f"Inventory JSON is invalid: {path} "
            f"({exc.msg} at line {exc.lineno} column {exc.colno})"
        ) from exc
    except UnicodeDecodeError as exc:
        raise InventoryError(f"Inventory is not valid UTF-8: {path} ({exc})") from exc
    except OSError as exc:
        raise InventoryError(f"Cannot read inventory: {path} ({exc})") from exc
    if not isinstance(data, list):
        raise InventoryError(f"Inventory must be a JSON array: {path}")

    seen: dict[str, int] = {}
    devices: list[dict[str, Any]] = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise InventoryError(
                f"Inventory item at index {index} is not an object: {path}"
            )
        raw_id = item.get("id")
        if raw_id is None or (isinstance(raw_id, str) and not raw_id.strip()):
            raise InventoryError(
                f"Inventory item at index {index} is missing id: {path}"
            )
        device_id = str(raw_id).strip()
        # LAN-172: the id names directories under raw/ data/ backups/ and is matched
        # verbatim elsewhere, so it must be a string with no surrounding spaces.
        if not isinstance(raw_id, str) or raw_id != device_id:
            raise InventoryError(
                f"Inventory id {raw_id!r} at index {index} must be a string without "
                f"leading or trailing spaces: {path}"
            )
        if not _DEVICE_ID_RE.fullmatch(device_id):
            raise InventoryError(
                f"Inventory id {device_id!r} is invalid "
                f"(use letters, digits, '_' or '-'; no path characters): {path}"
            )
        # Windows paths are case-insensitive: dev-01 and DEV-01 share one directory.
        folded = device_id.casefold()
        if folded in seen:
            raise InventoryError(
                f"Duplicate inventory id {device_id!r} (ids differing only in case count as one; "
                f"first at index {seen[folded]}, again at {index}): {path}"
            )
        enabled = item.get("enabled", True)
        if not isinstance(enabled, bool):
            raise InventoryError(
                f"Inventory id {device_id!r}: enabled must be true or false, got {enabled!r}: {path}"
            )
        seen[folded] = index
        devices.append(item)
    return devices


def get_device(path: Path, device_id: str) -> dict[str, Any]:
    """Return a single device by id. Raises InventoryError if missing or disabled."""
    devices = load_inventory(path)
    match = next((d for d in devices if str(d.get("id") or "") == device_id), None)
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
    _require_ssh_port(device_id, match.get("ssh_port"))
    return match


def resolve_legacy_algorithms(device: dict[str, Any], global_default: bool) -> bool:
    """Per-device ``legacy_algorithms`` override of ``ssh.allow_legacy_algorithms``.

    Absent or ``null``: the global setting applies. Present: must be a JSON boolean.
    """
    raw = device.get("legacy_algorithms")
    if raw is None:
        return bool(global_default)
    if not isinstance(raw, bool):
        raise InventoryError(
            f"Device {device.get('id', '<unknown>')} legacy_algorithms must be a "
            f"boolean, got {raw!r}"
        )
    return raw


def _require_ssh_port(device_id: str, raw: Any) -> int:
    if isinstance(raw, bool) or raw is None:
        raise InventoryError(
            f"Device {device_id} ssh_port is not an integer: {raw!r}"
        )
    try:
        port = int(raw)
    except (TypeError, ValueError) as exc:
        raise InventoryError(
            f"Device {device_id} ssh_port is not an integer: {raw!r}"
        ) from exc
    if port < 1 or port > 65535:
        raise InventoryError(f"Device {device_id} ssh_port out of range: {port}")
    return port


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
