"""Single-device basic collection orchestration."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.config import PROJECT_ROOT, load_settings
from aion.inventory import InventoryError, get_device, resolve_device_ssh_key
from aion.parsers.dptech_basic import parse_dptech_basic
from aion.parsers.h3c_basic import parse_h3c_basic
from aion.parsers.huawei_basic import parse_huawei_basic
from aion.paths import (
    backups_device_file,
    command_to_filename,
    data_device_dir,
    raw_device_dir,
)
from aion.profiles.basic import CollectCommand, get_basic_commands
from aion.ssh.client import SSHClient, SSHError
from aion.storage import write_json, write_raw


@dataclass
class CommandResult:
    name: str
    command: str
    ok: bool
    required: bool
    raw_path: str | None = None
    error: str | None = None
    bytes: int = 0


@dataclass
class CollectResult:
    success: bool
    device_id: str
    exit_hint: int  # 0 success, 1 collect fail (caller maps inventory to 2)
    meta: dict[str, Any] = field(default_factory=dict)
    message: str = ""


def collect_basic(
    device_id: str,
    *,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
) -> CollectResult:
    """
    Run basic profile against one device.

    Raises InventoryError for inventory/parameter issues (CLI -> exit 2).
    Returns CollectResult with success flag for collect/connect issues (CLI -> 0/1).
    """
    root = project_root or PROJECT_ROOT
    settings = settings if settings is not None else load_settings()
    ssh_cfg = settings.get("ssh", {})

    device = get_device(inventory_path, device_id)
    vendor = device["vendor"]
    device_type = device.get("device_type")

    try:
        # Pass device_type for vendor+type profile selection when needed.
        # Huawei firewall currently shares the switch basic command table.
        commands = get_basic_commands(vendor, device_type=device_type)
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc

    # SSH key: inventory.ssh_key only → ~/.ssh/<ssh_key> (no global fallback)
    key_path = resolve_device_ssh_key(device)

    collect_day = day or date.today()
    raw_dir = raw_device_dir(device_id, collect_day, root)
    data_dir = data_device_dir(device_id, collect_day, root)
    raw_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cmd_results: list[CommandResult] = []
    raw_outputs: dict[str, str] = {}

    host = device["management_ip"]
    username = device["username"]
    port = int(device.get("ssh_port") or 22)

    client_kwargs = {
        "host": host,
        "username": username,
        "port": port,
        "private_key_path": key_path,
        "connect_timeout": float(ssh_cfg.get("connect_timeout", 20)),
        "banner_timeout": float(ssh_cfg.get("banner_timeout", 20)),
        "auth_timeout": float(ssh_cfg.get("auth_timeout", 20)),
        "command_timeout": float(ssh_cfg.get("command_timeout", 60)),
        "max_retries": int(ssh_cfg.get("max_retries", 3)),
        "retry_interval": float(ssh_cfg.get("retry_interval", 2)),
        "max_more_pages": int(ssh_cfg.get("max_more_pages", 5000)),
        "allow_legacy_algorithms": bool(ssh_cfg.get("allow_legacy_algorithms", True)),
    }
    config_timeout = float(ssh_cfg.get("config_command_timeout", 300))

    try:
        with SSHClient(**client_kwargs) as client:
            for item in commands:
                result = _run_one_command(
                    client,
                    item,
                    raw_dir=raw_dir,
                    config_timeout=config_timeout,
                    collect_day=collect_day,
                    device_id=device_id,
                    root=root,
                )
                cmd_results.append(result)
                if result.ok and result.name:
                    # re-read for parser from disk is possible; keep in memory
                    raw_file = raw_dir / command_to_filename(item.command)
                    if raw_file.is_file():
                        raw_outputs[item.name] = raw_file.read_text(encoding="utf-8")
    except SSHError as exc:
        finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meta = _build_meta(
            device=device,
            started=started,
            finished=finished,
            collect_day=collect_day,
            key_path=key_path,
            cmd_results=cmd_results,
            success=False,
            error=str(exc),
            raw_dir=raw_dir,
            data_dir=data_dir,
        )
        write_json(data_dir / "meta.json", meta)
        return CollectResult(
            success=False,
            device_id=device_id,
            exit_hint=1,
            meta=meta,
            message=str(exc),
        )

    required_failed = [r for r in cmd_results if r.required and not r.ok]
    success = len(required_failed) == 0

    # Structured parse by vendor (stage 1: Huawei + H3C + DPtech)
    parsed: dict[str, Any] = {}
    if vendor == "Huawei":
        parsed = parse_huawei_basic(raw_outputs)
    elif vendor == "H3C":
        parsed = parse_h3c_basic(raw_outputs)
    elif vendor == "DPtech":
        parsed = parse_dptech_basic(raw_outputs)

    if parsed:
        identity = parsed.get("identity", {}) or {}
        # Fill hostname from inventory when CLI output has no sysname
        if not identity.get("hostname"):
            identity["hostname"] = device.get("hostname")
        if not identity.get("model") and device.get("model"):
            identity["model"] = device.get("model")
        write_json(data_dir / "identity.json", identity)
        write_json(data_dir / "resources.json", parsed.get("resources", {}))
        write_json(data_dir / "interfaces.json", parsed.get("interfaces", {}))

    config_cmd = next((r for r in cmd_results if r.name == "current_configuration"), None)
    config_info = {
        "collected": bool(config_cmd and config_cmd.ok),
        "raw_path": config_cmd.raw_path if config_cmd else None,
        "bytes": config_cmd.bytes if config_cmd else 0,
        "backup_path": None,
    }
    backup_file = backups_device_file(device_id, collect_day, root)
    if config_cmd and config_cmd.ok and backup_file.is_file():
        config_info["backup_path"] = str(backup_file)
    write_json(data_dir / "config_backup.json", config_info)

    finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    meta = _build_meta(
        device=device,
        started=started,
        finished=finished,
        collect_day=collect_day,
        key_path=key_path,
        cmd_results=cmd_results,
        success=success,
        error=None if success else "One or more required commands failed",
        raw_dir=raw_dir,
        data_dir=data_dir,
    )
    write_json(data_dir / "meta.json", meta)

    msg = "OK" if success else meta["error"]
    return CollectResult(
        success=success,
        device_id=device_id,
        exit_hint=0 if success else 1,
        meta=meta,
        message=msg or "",
    )


# Device CLI rejected the command (SSH still returned text). Conservative
# phrases only — do not use generic tokens like "error" that appear in configs.
_CLI_REJECTED_RE = re.compile(
    r"(unrecognized command|unknown command|wrong parameter|"
    r"incomplete command found|ambiguous command)",
    re.IGNORECASE,
)


def _cli_rejected_message(output: str) -> str | None:
    """Return a short error if output is a CLI reject, else None."""
    if not output:
        return None
    # Only treat as reject when the body is short (real show/display output is longer).
    sample = output.strip()
    if len(sample) > 800:
        return None
    if _CLI_REJECTED_RE.search(sample):
        for ln in sample.splitlines():
            text = ln.strip()
            if _CLI_REJECTED_RE.search(text):
                return text[:200]
        return "CLI rejected command"
    return None


def _run_one_command(
    client: SSHClient,
    item: CollectCommand,
    *,
    raw_dir: Path,
    config_timeout: float,
    collect_day: date,
    device_id: str,
    root: Path,
) -> CommandResult:
    filename = command_to_filename(item.command)
    raw_path = raw_dir / filename
    timeout = config_timeout if item.is_config else None
    try:
        output = client.run(item.command, timeout=timeout)
        write_raw(raw_path, output)
        rejected = _cli_rejected_message(output)
        if rejected:
            return CommandResult(
                name=item.name,
                command=item.command,
                ok=False,
                required=item.required,
                raw_path=str(raw_path),
                error=rejected,
                bytes=len(output.encode("utf-8")),
            )
        if item.is_config and output.strip():
            backup = backups_device_file(device_id, collect_day, root)
            write_raw(backup, output)
        return CommandResult(
            name=item.name,
            command=item.command,
            ok=True,
            required=item.required,
            raw_path=str(raw_path),
            bytes=len(output.encode("utf-8")),
        )
    except SSHError as exc:
        # still write empty/error marker for traceability
        write_raw(raw_path, f"[collect error] {exc}\n")
        return CommandResult(
            name=item.name,
            command=item.command,
            ok=False,
            required=item.required,
            raw_path=str(raw_path),
            error=str(exc),
            bytes=0,
        )


def _build_meta(
    *,
    device: dict[str, Any],
    started: str,
    finished: str,
    collect_day: date,
    key_path: Path,
    cmd_results: list[CommandResult],
    success: bool,
    error: str | None,
    raw_dir: Path,
    data_dir: Path,
) -> dict[str, Any]:
    return {
        "device_id": device.get("id"),
        "hostname": device.get("hostname"),
        "management_ip": device.get("management_ip"),
        "vendor": device.get("vendor"),
        "model": device.get("model"),
        "profile": "basic",
        "collection_date": collect_day.isoformat(),
        "started_at": started,
        "finished_at": finished,
        "success": success,
        "error": error,
        "ssh_key": str(key_path),
        "raw_dir": str(raw_dir),
        "data_dir": str(data_dir),
        "commands": [
            {
                "name": r.name,
                "command": r.command,
                "ok": r.ok,
                "required": r.required,
                "raw_path": r.raw_path,
                "bytes": r.bytes,
                "error": r.error,
            }
            for r in cmd_results
        ],
    }
