"""Single-device and sequential-batch collection orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from aion.cli_reject import cli_rejected_message as _cli_rejected_message
from aion.config import PROJECT_ROOT, ConfigError, known_hosts_path, load_settings
from aion.inventory import InventoryError, get_device, load_inventory, resolve_device_ssh_key
from aion.parsers.dptech_basic import parse_dptech_basic
from aion.parsers.h3c_basic import parse_h3c_basic
from aion.parsers.huawei_basic import parse_huawei_basic
from aion.parsers.dptech_standard import parse_dptech_standard
from aion.parsers.h3c_standard import parse_h3c_standard
from aion.parsers.huawei_standard import parse_huawei_standard
from aion.paths import (
    backups_device_file,
    command_to_filename,
    data_day_dir,
    data_device_dir,
    raw_device_dir,
    summary_profile_file,
)
from aion.profiles.basic import CollectCommand, get_basic_commands, supports_basic_profile
from aion.profiles.standard import (
    STANDARD_LONG_TIMEOUT_NAMES,
    get_standard_commands,
    supports_standard_profile,
)
from aion.ssh.client import SSHClient, SSHError
from aion.storage import write_json, write_raw

SUPPORTED_PROFILES = ("basic", "standard")


def _ssh_client_kwargs(
    device: dict[str, Any],
    ssh_cfg: dict[str, Any],
    key_path: Path,
    settings: dict[str, Any],
) -> dict[str, Any]:
    """Session kwargs for the self-built SSH client (no command-table data)."""
    device_id = device.get("id", "<unknown>")
    try:
        port = int(device.get("ssh_port") or 22)
    except (TypeError, ValueError) as exc:
        raise InventoryError(
            f"Device {device_id} ssh_port is not an integer: {device.get('ssh_port')!r}"
        ) from exc
    try:
        return {
            "host": device["management_ip"],
            "username": device["username"],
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
            "known_hosts_path": known_hosts_path(settings),
        }
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Invalid SSH settings types: {exc}") from exc


def _config_command_timeout(ssh_cfg: dict[str, Any]) -> float:
    try:
        return float(ssh_cfg.get("config_command_timeout", 300))
    except (TypeError, ValueError) as exc:
        raise ConfigError(
            "Invalid SSH settings ssh.config_command_timeout: "
            f"{ssh_cfg.get('config_command_timeout')!r}"
        ) from exc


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


@dataclass
class DeviceOutcome:
    """One inventory row after batch selection / collection."""

    device_id: str
    hostname: str = ""
    vendor: str = ""
    management_ip: str = ""
    # ok | fail | skipped | not_attempted
    status: str = "fail"
    message: str = ""


@dataclass
class BatchResult:
    profile: str
    success: bool
    exit_hint: int
    collection_date: str
    started_at: str
    finished_at: str
    fail_fast: bool
    outcomes: list[DeviceOutcome] = field(default_factory=list)
    summary_path: str | None = None

    @property
    def eligible_count(self) -> int:
        return sum(1 for o in self.outcomes if o.status != "skipped")

    @property
    def attempted_count(self) -> int:
        return sum(1 for o in self.outcomes if o.status in ("ok", "fail"))

    @property
    def succeeded_count(self) -> int:
        return sum(1 for o in self.outcomes if o.status == "ok")

    @property
    def failed_count(self) -> int:
        return sum(1 for o in self.outcomes if o.status == "fail")

    @property
    def skipped_count(self) -> int:
        return sum(1 for o in self.outcomes if o.status == "skipped")


def require_profile(profile: str) -> str:
    """Return profile if supported; otherwise raise InventoryError (CLI exit 2)."""
    name = (profile or "").strip()
    if name not in SUPPORTED_PROFILES:
        supported = ", ".join(SUPPORTED_PROFILES)
        raise InventoryError(
            f"Unsupported profile {profile!r} (supported: {supported})"
        )
    return name


def profile_skip_reason(device: dict[str, Any], profile: str) -> str | None:
    """
    Why a device is not a batch target for ``profile``, or None if eligible.

    Eligible: enabled, non-empty filename-only ssh_key, vendor implements profile.
    """
    if not device.get("enabled", True):
        return "disabled"
    name = device.get("ssh_key")
    if name is None or not str(name).strip():
        return "missing ssh_key"
    name = str(name).strip()
    if any(sep in name for sep in ("/", "\\")) or name in (".", ".."):
        return "ssh_key must be a filename only"
    vendor = str(device.get("vendor") or "")
    if profile == "basic":
        if not supports_basic_profile(vendor):
            return f"basic profile not implemented for vendor={vendor!r}"
        return None
    if profile == "standard":
        dtype = device.get("device_type")
        if not supports_standard_profile(vendor, dtype):
            if vendor == "DPtech":
                return (
                    f"standard profile not implemented for vendor='DPtech' "
                    f"device_type={dtype!r}"
                )
            return f"standard profile not implemented for vendor={vendor!r}"
        return None
    return f"unsupported profile {profile!r}"


def basic_skip_reason(device: dict[str, Any]) -> str | None:
    """Why a device is not a basic-batch target, or None if it should be collected."""
    return profile_skip_reason(device, "basic")


def select_basic_devices(
    devices: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[DeviceOutcome]]:
    """Split inventory rows into eligible targets and skipped outcomes (array order)."""
    eligible: list[dict[str, Any]] = []
    skipped: list[DeviceOutcome] = []
    for device in devices:
        reason = basic_skip_reason(device)
        if reason is None:
            eligible.append(device)
            continue
        skipped.append(
            _outcome_from_device(device, status="skipped", message=reason)
        )
    return eligible, skipped


def collect_one(
    device_id: str,
    *,
    profile: str,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
) -> CollectResult:
    """Dispatch one device to the requested profile (basic or standard)."""
    name = require_profile(profile)
    if name == "standard":
        return collect_standard(
            device_id,
            inventory_path=inventory_path,
            settings=settings,
            day=day,
            project_root=project_root,
        )
    return collect_basic(
        device_id,
        inventory_path=inventory_path,
        settings=settings,
        day=day,
        project_root=project_root,
    )


def collect_batch(
    *,
    profile: str,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
    fail_fast: bool = False,
    on_start: Callable[[int, int, dict[str, Any]], None] | None = None,
    on_done: Callable[[DeviceOutcome, CollectResult | None], None] | None = None,
) -> BatchResult:
    """
    Sequential collection in inventory array order.

    Single-process, no threads. Per-device failures are recorded and the
    loop continues unless ``fail_fast`` is set. Inventory-file errors raise
    InventoryError (CLI exit 2); per-device errors become fail outcomes.
    Standard batch skips vendors that do not implement the profile.
    """
    require_profile(profile)
    root = project_root or PROJECT_ROOT
    settings = settings if settings is not None else load_settings()
    collect_day = day or date.today()
    devices = load_inventory(inventory_path)

    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    outcomes: list[DeviceOutcome] = []
    stop_remaining = False
    eligible_total = sum(
        1 for d in devices if profile_skip_reason(d, profile) is None
    )
    attempted_index = 0

    for device in devices:
        reason = profile_skip_reason(device, profile)
        if reason is not None:
            outcome = _outcome_from_device(device, status="skipped", message=reason)
            outcomes.append(outcome)
            continue
        if stop_remaining:
            outcome = _outcome_from_device(
                device,
                status="not_attempted",
                message="not attempted (--fail-fast)",
            )
            outcomes.append(outcome)
            continue

        attempted_index += 1
        if on_start is not None:
            on_start(attempted_index, eligible_total, device)

        device_result: CollectResult | None = None
        try:
            device_result = collect_one(
                str(device.get("id") or ""),
                profile=profile,
                inventory_path=inventory_path,
                settings=settings,
                day=collect_day,
                project_root=root,
            )
            if device_result.success:
                outcome = _outcome_from_device(
                    device, status="ok", message=device_result.message or "OK"
                )
            else:
                outcome = _outcome_from_device(
                    device,
                    status="fail",
                    message=device_result.message or "collection failed",
                )
                if fail_fast:
                    stop_remaining = True
        except InventoryError as exc:
            outcome = _outcome_from_device(device, status="fail", message=str(exc))
            if fail_fast:
                stop_remaining = True
        except Exception as exc:  # noqa: BLE001 — one device must not abort the batch
            outcome = _outcome_from_device(
                device, status="fail", message=f"unexpected: {exc}"
            )
            if fail_fast:
                stop_remaining = True

        outcomes.append(outcome)
        if on_done is not None:
            on_done(outcome, device_result)

    finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    failed = [o for o in outcomes if o.status == "fail"]
    success = len(failed) == 0
    batch = BatchResult(
        profile=profile,
        success=success,
        exit_hint=0 if success else 1,
        collection_date=collect_day.isoformat(),
        started_at=started,
        finished_at=finished,
        fail_fast=fail_fast,
        outcomes=outcomes,
    )
    batch.summary_path = str(_write_batch_summary(batch, collect_day, root))
    return batch


def _outcome_from_device(
    device: dict[str, Any], *, status: str, message: str
) -> DeviceOutcome:
    return DeviceOutcome(
        device_id=str(device.get("id") or ""),
        hostname=str(device.get("hostname") or ""),
        vendor=str(device.get("vendor") or ""),
        management_ip=str(device.get("management_ip") or ""),
        status=status,
        message=message,
    )


def _write_batch_summary(result: BatchResult, day: date, root: Path) -> Path:
    payload = {
        "profile": result.profile,
        "mode": "all",
        "order": "inventory-array",
        "collection_date": result.collection_date,
        "started_at": result.started_at,
        "finished_at": result.finished_at,
        "fail_fast": result.fail_fast,
        "eligible_count": result.eligible_count,
        "attempted_count": result.attempted_count,
        "succeeded_count": result.succeeded_count,
        "failed_count": result.failed_count,
        "skipped_count": result.skipped_count,
        "not_attempted_count": sum(
            1 for o in result.outcomes if o.status == "not_attempted"
        ),
        "success": result.success,
        "devices": [
            {
                "device_id": o.device_id,
                "hostname": o.hostname,
                "vendor": o.vendor,
                "management_ip": o.management_ip,
                "status": o.status,
                "message": o.message,
            }
            for o in result.outcomes
        ],
    }
    # Profile-specific file is the source of truth; summary.json is last-run only.
    path = summary_profile_file(result.profile, day, root)
    write_json(path, payload)
    write_json(data_day_dir(day, root) / "summary.json", payload)
    return path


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
    Unexpected non-SSH exceptions (disk I/O, parse) also write fail meta (exit 1).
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

    client_kwargs = _ssh_client_kwargs(device, ssh_cfg, key_path, settings)
    config_timeout = _config_command_timeout(ssh_cfg)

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

        config_cmd = next(
            (r for r in cmd_results if r.name == "current_configuration"), None
        )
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
            profile="basic",
        )
        _write_device_meta(data_dir, meta, "basic")

        msg = "OK" if success else meta["error"]
        return CollectResult(
            success=success,
            device_id=device_id,
            exit_hint=0 if success else 1,
            meta=meta,
            message=msg or "",
        )
    except (InventoryError, ConfigError):
        raise
    except SSHError as exc:
        return _collect_failure_result(
            device=device,
            device_id=device_id,
            started=started,
            collect_day=collect_day,
            key_path=key_path,
            cmd_results=cmd_results,
            raw_dir=raw_dir,
            data_dir=data_dir,
            profile="basic",
            error=str(exc),
        )
    except Exception as exc:  # noqa: BLE001 — disk/parse must leave fail meta
        return _collect_failure_result(
            device=device,
            device_id=device_id,
            started=started,
            collect_day=collect_day,
            key_path=key_path,
            cmd_results=cmd_results,
            raw_dir=raw_dir,
            data_dir=data_dir,
            profile="basic",
            error=f"{type(exc).__name__}: {exc}",
        )


def collect_standard(
    device_id: str,
    *,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
) -> CollectResult:
    """
    Run standard profile against one device (Huawei + H3C + DPtech LSW/ADX).

    Raises InventoryError for inventory/unsupported-vendor issues (CLI -> 2).
    All standard commands are optional: SSH success + loop finished => success.
    Empty alarm output is a successful command (active_count=0).
    Unexpected non-SSH exceptions (disk I/O, parse) write fail meta (exit 1).
    Does not write config_backup.
    """
    root = project_root or PROJECT_ROOT
    settings = settings if settings is not None else load_settings()
    ssh_cfg = settings.get("ssh", {})

    device = get_device(inventory_path, device_id)
    vendor = device["vendor"]
    device_type = device.get("device_type")

    try:
        commands = get_standard_commands(vendor, device_type=device_type)
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc

    key_path = resolve_device_ssh_key(device)

    collect_day = day or date.today()
    raw_dir = raw_device_dir(device_id, collect_day, root)
    data_dir = data_device_dir(device_id, collect_day, root)
    raw_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)

    started = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cmd_results: list[CommandResult] = []
    raw_outputs: dict[str, str] = {}

    client_kwargs = _ssh_client_kwargs(device, ssh_cfg, key_path, settings)
    config_timeout = _config_command_timeout(ssh_cfg)

    try:
        with SSHClient(**client_kwargs) as client:
            for item in commands:
                long_to = (
                    config_timeout if item.name in STANDARD_LONG_TIMEOUT_NAMES else None
                )
                result = _run_one_command(
                    client,
                    item,
                    raw_dir=raw_dir,
                    config_timeout=config_timeout,
                    collect_day=collect_day,
                    device_id=device_id,
                    root=root,
                    timeout_override=long_to,
                )
                cmd_results.append(result)
                if result.ok and result.name:
                    raw_file = raw_dir / command_to_filename(item.command)
                    if raw_file.is_file():
                        raw_outputs[item.name] = raw_file.read_text(encoding="utf-8")

        required_failed = [r for r in cmd_results if r.required and not r.ok]
        success = len(required_failed) == 0

        parsed: dict[str, Any] = {}
        if vendor == "Huawei":
            parsed = parse_huawei_standard(raw_outputs)
        elif vendor == "H3C":
            parsed = parse_h3c_standard(raw_outputs)
        elif vendor == "DPtech":
            parsed = parse_dptech_standard(raw_outputs)

        if parsed:
            write_json(data_dir / "stack.json", parsed.get("stack", {}))
            write_json(data_dir / "environment.json", parsed.get("environment", {}))
            write_json(data_dir / "alarms.json", parsed.get("alarms", {}))
            write_json(data_dir / "clock.json", parsed.get("clock", {}))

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
            profile="standard",
        )
        _write_device_meta(data_dir, meta, "standard")

        msg = "OK" if success else meta["error"]
        return CollectResult(
            success=success,
            device_id=device_id,
            exit_hint=0 if success else 1,
            meta=meta,
            message=msg or "",
        )
    except (InventoryError, ConfigError):
        raise
    except SSHError as exc:
        return _collect_failure_result(
            device=device,
            device_id=device_id,
            started=started,
            collect_day=collect_day,
            key_path=key_path,
            cmd_results=cmd_results,
            raw_dir=raw_dir,
            data_dir=data_dir,
            profile="standard",
            error=str(exc),
        )
    except Exception as exc:  # noqa: BLE001 — disk/parse must leave fail meta
        return _collect_failure_result(
            device=device,
            device_id=device_id,
            started=started,
            collect_day=collect_day,
            key_path=key_path,
            cmd_results=cmd_results,
            raw_dir=raw_dir,
            data_dir=data_dir,
            profile="standard",
            error=f"{type(exc).__name__}: {exc}",
        )


def _write_device_meta(data_dir: Path, meta: dict[str, Any], profile: str) -> None:
    """Write meta_<profile>.json (source of truth) and last-run meta.json."""
    write_json(data_dir / f"meta_{profile}.json", meta)
    write_json(data_dir / "meta.json", meta)


def _collect_failure_result(
    *,
    device: dict[str, Any],
    device_id: str,
    started: str,
    collect_day: date,
    key_path: Path,
    cmd_results: list[CommandResult],
    raw_dir: Path,
    data_dir: Path,
    profile: str,
    error: str,
) -> CollectResult:
    """Write fail meta and return exit_hint=1. Do not delete existing artifacts."""
    finished = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    meta = _build_meta(
        device=device,
        started=started,
        finished=finished,
        collect_day=collect_day,
        key_path=key_path,
        cmd_results=cmd_results,
        success=False,
        error=error,
        raw_dir=raw_dir,
        data_dir=data_dir,
        profile=profile,
    )
    try:
        _write_device_meta(data_dir, meta, profile)
    except Exception:  # noqa: BLE001 — still report collect fail if meta I/O dies
        pass
    return CollectResult(
        success=False,
        device_id=device_id,
        exit_hint=1,
        meta=meta,
        message=error,
    )


def _run_one_command(
    client: SSHClient,
    item: CollectCommand,
    *,
    raw_dir: Path,
    config_timeout: float,
    collect_day: date,
    device_id: str,
    root: Path,
    timeout_override: float | None = None,
) -> CommandResult:
    filename = command_to_filename(item.command)
    raw_path = raw_dir / filename
    if timeout_override is not None:
        timeout = timeout_override
    else:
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
    profile: str = "basic",
) -> dict[str, Any]:
    return {
        "device_id": device.get("id"),
        "hostname": device.get("hostname"),
        "management_ip": device.get("management_ip"),
        "vendor": device.get("vendor"),
        "model": device.get("model"),
        "profile": profile,
        "collection_date": collect_day.isoformat(),
        "started_at": started,
        "finished_at": finished,
        "success": success,
        "error": error,
        "ssh_key": key_path.name,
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
