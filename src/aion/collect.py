"""Single-device and sequential-batch collection orchestration."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable

from aion.cli_reject import cli_rejected_message as _cli_rejected_message
from aion.config import ConfigError, known_hosts_path, load_settings, resolve_data_root
from aion.inventory import (
    InventoryError,
    get_device,
    load_inventory,
    resolve_device_ssh_key,
    resolve_legacy_algorithms,
)
from aion.paths import (
    backups_device_file,
    command_to_filename,
    data_day_dir,
    data_device_dir,
    raw_device_dir,
    summary_profile_file,
)
from aion.profiles.basic import CollectCommand, get_basic_commands
from aion.profiles.capabilities import confirmed_unsupported_names
from aion.profiles.standard import (
    STANDARD_LONG_TIMEOUT_NAMES,
    get_standard_commands,
)
from aion.ssh.client import SSHClient, SSHError
from aion.storage import write_json, write_raw
from aion.vendors import get_plugin

SUPPORTED_PROFILES = ("basic", "standard")

# Idle-timeout raw files keep at most this many UTF-8 bytes of the buffer
# already read. Hard cap so a stuck pager cannot fill the disk. Not a setting.
_IDLE_TIMEOUT_RAW_CAP_BYTES = 65536


@dataclass(frozen=True)
class _ProfileSpec:
    """Orchestration differences only — not a vendor plugin (R1)."""

    name: str
    get_commands: Callable[..., list[CollectCommand]]
    json_files: tuple[str, ...]
    write_config_backup: bool
    long_timeout_names: frozenset[str]


_PROFILE_SPECS: dict[str, _ProfileSpec] = {
    "basic": _ProfileSpec(
        name="basic",
        get_commands=get_basic_commands,
        json_files=("identity", "resources", "interfaces"),
        write_config_backup=True,
        long_timeout_names=frozenset(),
    ),
    "standard": _ProfileSpec(
        name="standard",
        get_commands=get_standard_commands,
        json_files=("stack", "environment", "alarms", "clock"),
        write_config_backup=False,
        long_timeout_names=STANDARD_LONG_TIMEOUT_NAMES,
    ),
}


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
    allow_legacy = resolve_legacy_algorithms(
        device, bool(ssh_cfg.get("allow_legacy_algorithms", True))
    )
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
            "allow_legacy_algorithms": allow_legacy,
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
    # True when the payload ``str.strip()`` is non-empty. Independent of
    # ``bytes``: whitespace-only output has a positive byte count and is
    # still blank to the parsers. Failed commands record the fragment, not
    # the ``[collect error]`` line (same split as ``bytes``).
    nonblank: bool = False
    # The device answered with a CLI reject (not a timeout or SSH error).
    rejected: bool = False
    # Rejected, and the series/release registry says the command does not
    # exist there (``confirmed_unsupported_names``). Written to the meta.
    unsupported: bool = False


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
    dtype = device.get("device_type")
    plugin = get_plugin(vendor)
    if profile == "basic":
        if plugin is None:
            return f"basic profile not implemented for vendor={vendor!r}"
        return plugin.skip_reason("basic", dtype)
    if profile == "standard":
        if plugin is None:
            return f"standard profile not implemented for vendor={vendor!r}"
        return plugin.skip_reason("standard", dtype)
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
    return _collect_profile(
        device_id,
        profile=profile,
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
    settings = settings if settings is not None else load_settings()
    root = project_root if project_root is not None else resolve_data_root(settings)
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
    """Run basic profile against one device. Thin wrapper over `_collect_profile`."""
    return _collect_profile(
        device_id,
        profile="basic",
        inventory_path=inventory_path,
        settings=settings,
        day=day,
        project_root=project_root,
    )


def collect_standard(
    device_id: str,
    *,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
) -> CollectResult:
    """Run standard profile against one device. Thin wrapper over `_collect_profile`."""
    return _collect_profile(
        device_id,
        profile="standard",
        inventory_path=inventory_path,
        settings=settings,
        day=day,
        project_root=project_root,
    )


def _recorded_software_version(device_id: str, day: date, root: Path) -> str | None:
    """Same-day basic ``identity.json`` software, or None when it is absent.

    Standard selection may use this string. It does not open SSH and does not
    read another day's identity. Missing or unreadable JSON fails closed.
    """
    path = data_device_dir(device_id, day, root) / "identity.json"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    software = payload.get("software_version")
    if not isinstance(software, str):
        return None
    software = software.strip()
    return software or None


def _parse_outputs(
    profile: str,
    vendor: str,
    raw_outputs: dict[str, str],
    model: str | None = None,
    software: str | None = None,
    *,
    commands: Sequence[CollectCommand] | None = None,
) -> dict[str, Any]:
    """Vendor parse dispatch via the plugin registry (R1).

    ``commands`` is the table this run planned to execute. It is not filtered
    by success. Plugins that do not read it ignore the argument.
    """
    plugin = get_plugin(vendor)
    if plugin is None:
        return {}
    return plugin.parse(
        profile,
        raw_outputs,
        model=model,
        software=software,
        commands=commands,
    )


def _write_parsed_outputs(
    spec: _ProfileSpec,
    *,
    parsed: dict[str, Any],
    device: dict[str, Any],
    data_dir: Path,
    cmd_results: list[CommandResult],
    collect_day: date,
    device_id: str,
    root: Path,
) -> None:
    if parsed:
        for key in spec.json_files:
            payload = parsed.get(key, {}) or {}
            if key == "identity":
                # Fill hostname from inventory when CLI output has no sysname
                if not payload.get("hostname"):
                    payload["hostname"] = device.get("hostname")
                if not payload.get("model") and device.get("model"):
                    payload["model"] = device.get("model")
            write_json(data_dir / f"{key}.json", payload)
    if not spec.write_config_backup:
        return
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


def _collect_profile(
    device_id: str,
    *,
    profile: str,
    inventory_path: Path,
    settings: dict[str, Any] | None = None,
    day: date | None = None,
    project_root: Path | None = None,
) -> CollectResult:
    """
    Single-device collection for basic or standard.

    Raises InventoryError for inventory/parameter issues (CLI -> exit 2).
    Collect/connect issues and unexpected non-SSH exceptions write fail meta
    (CLI -> 0/1). Does not delete already-written raw.
    """
    name = require_profile(profile)
    spec = _PROFILE_SPECS[name]
    settings = settings if settings is not None else load_settings()
    root = project_root if project_root is not None else resolve_data_root(settings)
    ssh_cfg = settings.get("ssh", {})

    device = get_device(inventory_path, device_id)
    vendor = device["vendor"]
    device_type = device.get("device_type")
    collect_day = day or date.today()
    software = (
        _recorded_software_version(device_id, collect_day, root)
        if name == "standard"
        else None
    )

    try:
        commands = spec.get_commands(
            vendor,
            device_type=device_type,
            model=device.get("model"),
            software=software,
        )
    except ValueError as exc:
        raise InventoryError(str(exc)) from exc
    unsupported_names = (
        confirmed_unsupported_names(vendor, device.get("model"), software)
        if name == "standard"
        else frozenset()
    )

    key_path = resolve_device_ssh_key(device)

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
                    config_timeout if item.name in spec.long_timeout_names else None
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
                if result.rejected and result.name in unsupported_names:
                    result.unsupported = True
                cmd_results.append(result)
                if result.ok and result.name:
                    raw_file = raw_dir / command_to_filename(item.command)
                    if raw_file.is_file():
                        raw_outputs[item.name] = raw_file.read_text(encoding="utf-8")

        required_failed = [r for r in cmd_results if r.required and not r.ok]
        success = len(required_failed) == 0

        parsed = _parse_outputs(
            name,
            vendor,
            raw_outputs,
            model=device.get("model"),
            software=software,
            commands=commands,
        )
        _write_parsed_outputs(
            spec,
            parsed=parsed,
            device=device,
            data_dir=data_dir,
            cmd_results=cmd_results,
            collect_day=collect_day,
            device_id=device_id,
            root=root,
        )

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
            profile=name,
        )
        _write_device_meta(data_dir, meta, name)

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
            profile=name,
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
            profile=name,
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


def _cap_idle_partial(text: str) -> tuple[str, bool]:
    """Keep a prefix of ``text`` within the raw-file cap.

    Returns ``(fragment, truncated)``. A split UTF-8 code point at the cut
    is dropped, so the fragment can be a few bytes under the cap.
    """
    encoded = text.encode("utf-8")
    if len(encoded) <= _IDLE_TIMEOUT_RAW_CAP_BYTES:
        return text, False
    fragment = encoded[:_IDLE_TIMEOUT_RAW_CAP_BYTES].decode("utf-8", errors="ignore")
    return fragment, True


def _payload_nonblank(text: str) -> bool:
    """Whether parsers would keep ``text`` (they skip ``not text.strip()``)."""
    return bool(text.strip())


def _idle_timeout_raw(exc: SSHError) -> tuple[str, int, bool]:
    """Raw file body, kept-fragment byte count, and fragment nonblank flag.

    Idle timeout carries ``exc.partial``. Other SSH errors do not, and stay
    error-line only with a zero byte count. The count is the fragment, not
    the error line, so an empty stall stays distinguishable from a large one.
    ``nonblank`` uses the same fragment: the error line is not payload.
    """
    partial = exc.partial if isinstance(exc.partial, str) else ""
    fragment, truncated = _cap_idle_partial(partial) if partial else ("", False)
    chunks: list[str] = []
    if fragment:
        chunks.append(fragment)
        if not fragment.endswith("\n"):
            chunks.append("\n")
    if truncated:
        kept = len(fragment.encode("utf-8"))
        total = len(partial.encode("utf-8"))
        chunks.append(
            f"[collect truncated] kept {kept} of {total} bytes "
            f"(cap {_IDLE_TIMEOUT_RAW_CAP_BYTES})\n"
        )
    chunks.append(f"[collect error] {exc}\n")
    return "".join(chunks), len(fragment.encode("utf-8")), _payload_nonblank(fragment)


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
                nonblank=_payload_nonblank(output),
                rejected=True,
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
            nonblank=_payload_nonblank(output),
        )
    except SSHError as exc:
        # Error line stays. An idle-timeout buffer is written beside it, capped.
        # Failed output never goes to backups/; that path is success + is_config.
        body, kept_bytes, nonblank = _idle_timeout_raw(exc)
        write_raw(raw_path, body)
        return CommandResult(
            name=item.name,
            command=item.command,
            ok=False,
            required=item.required,
            raw_path=str(raw_path),
            error=str(exc),
            bytes=kept_bytes,
            nonblank=nonblank,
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
                "nonblank": r.nonblank,
                "error": r.error,
                "unsupported": r.unsupported,
            }
            for r in cmd_results
        ],
    }
