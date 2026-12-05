"""Load one data/YYYY-MM-DD directory plus inventory into normalized records."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from aion.analysis.backup_continuity import apply_backup_continuity
from aion.paths import backups_device_file, data_day_dir

PROFILES = ("basic", "standard")


class DayLoadError(Exception):
    """data/YYYY-MM-DD is missing or unreadable (CLI maps to exit 2)."""


@dataclass
class ProfileBatch:
    present: bool = False
    # Summary file missing, but meta_<profile>.json shows the profile ran.
    incomplete: bool = False
    source: str = ""
    eligible: int | None = None
    succeeded: int | None = None
    failed: int | None = None
    skipped: int | None = None
    started_at: str | None = None
    finished_at: str | None = None
    devices: list[dict[str, Any]] = field(default_factory=list)
    parse_warnings: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DeviceRecord:
    """One device after merging inventory, summaries, and per-device JSON."""

    device_id: str
    hostname: str = ""
    management_ip: str = ""
    vendor: str = ""
    role: str = ""
    tags: list[str] = field(default_factory=list)
    site: str = ""
    device_type: str = ""
    in_inventory: bool = False
    has_data_dir: bool = False
    # True if any profile listed this device as ok or fail (attempted).
    attempted: bool = False
    statuses: dict[str, str | None] = field(default_factory=dict)
    status_sources: dict[str, str] = field(default_factory=dict)
    fail_messages: dict[str, str] = field(default_factory=dict)
    cpu_percent: float | None = None
    memory_percent: float | None = None
    alarm_active_count: int | None = None
    alarm_samples: list[str] = field(default_factory=list)
    recent_logs: list[str] = field(default_factory=list)
    ntp_synchronized: bool | None = None
    ntp_detail: str | None = None
    temperature_abnormal: int | None = None
    temperature_max_c: float | None = None
    env_power_faults: list[str] = field(default_factory=list)
    env_fan_faults: list[str] = field(default_factory=list)
    # None = no config_backup.json; True/False from collected.
    backup_collected: bool | None = None
    # Non-empty backups/YYYY-MM-DD/<id>.cfg for the same day.
    backup_on_disk: bool = False
    # collected=true OR on-disk cfg. Used for missing-backup risk.
    backup_present: bool = False
    # Judge backup only when the device was attempted or has a data dir.
    backup_applicable: bool = False
    # Continuity vs previous backups/<date>/<id>.cfg. Not a risk score input.
    backup_status: str = "not_applicable"
    backup_previous_date: str | None = None
    backup_change_summary: str = ""
    # Visibility only: JSON damage / unparsed log timestamps. Not a risk row.
    parse_warnings: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DaySnapshot:
    day: date
    root: Path
    day_dir: Path
    inventory: list[dict[str, Any]]
    inventory_by_id: dict[str, dict[str, Any]]
    profiles: dict[str, ProfileBatch]
    devices: list[DeviceRecord]


def _load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def _append_parse_warning(
    bucket: list[dict[str, Any]],
    *,
    code: str,
    file: str,
    message: str,
) -> None:
    bucket.append({"code": code, "file": file, "message": message})


def _read_json_object(
    path: Path, warnings: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Load a JSON object. Missing file → None with no warning.

    Existing but damaged / non-object JSON is recorded on ``warnings`` and
    returns None so callers must not treat it as empty metrics.
    """
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        _append_parse_warning(
            warnings,
            code="json_invalid",
            file=path.name,
            message=f"{path.name} JSON 损坏或无法读取，已忽略；不得当作空数据。",
        )
        return None
    if not isinstance(data, dict):
        _append_parse_warning(
            warnings,
            code="json_unexpected_type",
            file=path.name,
            message=f"{path.name} 不是 JSON 对象，已忽略；不得当作空数据。",
        )
        return None
    return data


def collect_parse_warnings(snapshot: DaySnapshot) -> list[dict[str, Any]]:
    """Flatten device-level (and summary-file) parse_warnings for analysis.json."""
    rows: list[dict[str, Any]] = []
    for profile, batch in snapshot.profiles.items():
        for warning in batch.parse_warnings:
            rows.append(
                {
                    "device_id": "",
                    "hostname": "",
                    "management_ip": "",
                    "vendor": "",
                    "profile": profile,
                    **warning,
                }
            )
    for rec in snapshot.devices:
        for warning in rec.parse_warnings:
            rows.append(
                {
                    "device_id": rec.device_id,
                    "hostname": rec.hostname,
                    "management_ip": rec.management_ip,
                    "vendor": rec.vendor,
                    **warning,
                }
            )
    return rows


_ENV_FAULT_TOKENS = ("fault", "fail", "abnormal", "error")


def _env_fault_ids(section: Any) -> list[str]:
    if not isinstance(section, dict):
        return []
    out: list[str] = []
    for item in section.get("items") or []:
        if not isinstance(item, dict):
            continue
        state = str(item.get("state") or "").strip().lower()
        online = str(item.get("online") or "").strip().lower()
        if not state or "absent" in state or online == "absent":
            continue
        if any(tok in state for tok in _ENV_FAULT_TOKENS):
            ident = str(item.get("id") or "").strip() or "?"
            chassis = item.get("chassis")
            out.append(f"{chassis}/{ident}" if chassis is not None else ident)
    return out


_SECTION_LABELS = {
    "power": "电源",
    "fans": "风扇",
    "temperature": "温度",
    "alarms": "活跃告警",
    "traps": "Trap 缓冲",
    "logs": "近期日志",
    "ntp": "NTP",
}


def _declared_inputs(*payloads: Any) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        declared = payload.get("inputs")
        if not isinstance(declared, dict):
            continue
        for key, names in declared.items():
            if key not in _SECTION_LABELS or not isinstance(names, list):
                continue
            out.append(
                (key, [str(n).strip() for n in names if isinstance(n, str) and n.strip()])
            )
    return out


def _environment_sources(environment: Any) -> dict[str, str]:
    """Section key → parser ``source`` when that section consumed real text."""
    out: dict[str, str] = {}
    if not isinstance(environment, dict):
        return out
    for key in ("power", "fans", "temperature"):
        section = environment.get(key)
        if not isinstance(section, dict):
            continue
        source = section.get("source")
        if isinstance(source, str) and source.strip():
            out[key] = source.strip()
    return out


def _command_nbytes(cmd: dict[str, Any]) -> int | None:
    """Byte length from meta, or None when the field is absent (legacy JSON).

    ``bool`` is an ``int`` subclass and is not a length. ``bytes`` stays the
    raw UTF-8 length, including whitespace-only output.
    """
    raw = cmd.get("bytes")
    if type(raw) is int:
        return raw
    return None


def _command_nonblank(cmd: dict[str, Any]) -> bool | None:
    """Collect-time ``bool(text.strip())``, or None when the field is absent.

    Only a real bool counts. Old meta has no ``nonblank`` and must keep the
    ``bytes`` rule instead of being re-read as whitespace.
    """
    raw = cmd.get("nonblank")
    if type(raw) is bool:
        return raw
    return None


def _command_has_payload(
    ok: bool, nbytes: int | None, nonblank: bool | None
) -> bool:
    """Whether the parser would keep this command instead of falling through.

    New meta: ``nonblank`` matches ``text.strip()``. Whitespace-only output
    is not payload even when ``bytes > 0``. Old meta (field absent): ``bytes
    != 0`` still counts, and missing ``bytes`` still counts, so a historical
    ok row is not reclassified.
    """
    if not ok:
        return False
    if nonblank is not None:
        return nonblank
    return nbytes != 0


def _fallback_is_covered(
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
) -> bool:
    """Whether the command the parser actually reads succeeded.

    Parsers walk ``inputs`` in order and keep the first ok command whose
    text is non-blank. An ok command with no payload falls through and does
    not cover a later failure. If every attempted command is blank, the last
    one is what the parser reads: an ok result there is legitimate empty
    output (no logs, a no-info notice is non-blank text and stops earlier),
    not a failure.
    """
    chosen_ok = False
    for name in tried:
        ok, _error, nbytes, nonblank = results[name]
        chosen_ok = ok
        if _command_has_payload(ok, nbytes, nonblank):
            return True
    return chosen_ok


def _foreign_alarm_names(alarms: Any) -> list[str]:
    """Commands whose text was not a parsable alarm table and did not stop the chain."""
    if not isinstance(alarms, dict):
        return []
    raw = alarms.get("foreign_commands")
    if not isinstance(raw, list):
        return []
    return [str(item).strip() for item in raw if isinstance(item, str) and str(item).strip()]


def _foreign_alarm_message(label: str, names: list[str]) -> str:
    """Successful text that is not an alarm table."""
    return (
        f"{label}命令有输出（{'、'.join(names)}）但不是告警表或行无法解析，"
        f"{label}状态未评估，不得当作正常。"
    )


def _error_detail(error: str) -> str:
    """``：`` plus the first 80 characters of a command error, or empty."""
    if not error:
        return ""
    return f"：{error[:80]}"


def _unsupported_section_message(
    label: str,
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
    unsupported: set[str],
) -> str | None:
    """``capability_unsupported`` text when every tried command is unsupported.

    Collect writes ``unsupported: true`` only for a CLI-rejected command whose
    series and release are registered as not having it. A timeout, an SSH
    error, or old meta without the flag is not unsupported, so the section
    keeps ``command_failed``. The section is still unevaluated, never normal.
    """
    if not tried or any(name not in unsupported for name in tried):
        return None
    error = next((results[name][1] for name in tried if results[name][1]), "")
    return (
        f"{label}：该型号与软件版本已确认不支持此项查询"
        f"（{'、'.join(tried)}{_error_detail(error)}），"
        f"{label}状态未评估，不得当作正常；与偶发命令失败不同，重采不会改变结果。"
    )


def _split_failed_empty(
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
) -> tuple[list[str], list[str]]:
    """Partition ``tried`` into execution failures and successful empty reads.

    Every name in ``tried`` is already in ``results``. The caller drops
    names the meta does not contain. An ok command with payload is in
    neither list: the parser kept that text.
    """
    failed: list[str] = []
    empty_ok: list[str] = []
    for name in tried:
        ok, _error, nbytes, nonblank = results[name]
        if not ok:
            failed.append(name)
        elif not _command_has_payload(ok, nbytes, nonblank):
            empty_ok.append(name)
    return failed, empty_ok


def _section_gap_message(
    label: str,
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
) -> str | None:
    """Wording for a section that has no usable command. None when ``tried`` is empty.

    Does not decide coverage. A blank-only chain uses the empty-success
    sentence. A mix names both groups. An all-failure chain keeps the
    historical 「全部失败」 sentence.
    """
    if not tried:
        return None
    failed, empty_ok = _split_failed_empty(tried, results)
    error = next((results[name][1] for name in failed if results[name][1]), "")
    detail = _error_detail(error)
    if empty_ok and failed:
        return (
            f"{label}采集无可用输出（{'、'.join(empty_ok)} 成功但为空，"
            f"{'、'.join(failed)} 失败{detail}），"
            f"{label}状态未评估，不得当作正常。"
        )
    if empty_ok:
        return (
            f"{label}采集无可用输出（{'、'.join(empty_ok)} 成功但为空），"
            f"{label}状态未评估，不得当作正常。"
        )
    return (
        f"{label}采集命令全部失败（{'、'.join(tried)}{detail}），"
        f"{label}状态未评估，不得当作正常。"
    )


def _uncovered_section_message(
    label: str,
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
) -> str | None:
    """``command_failed`` text when no attempted command covers the section.

    None when the parser's selected command succeeded, including a legitimate
    empty or whitespace-only result. Callers keep the historical wording.
    An H3C alarm chain with ``alarm_outcome`` does not use this coverage rule.
    """
    if not tried or _fallback_is_covered(tried, results):
        return None
    return _section_gap_message(label, tried, results)


def _alarm_chain_outcome(alarms: Any) -> str | None:
    """Parser chain result, or None when the payload has no outcome field.

    ``rows`` and ``empty`` are an accepted alarm table. ``empty`` includes an
    explicit no-alarm line and a recognized header with no data rows.
    ``unevaluated`` means the chain accepted no table. Missing means the
    older coverage rule, including a Huawei blank ``alarm_active`` success.
    """
    if not isinstance(alarms, dict):
        return None
    raw = alarms.get("alarm_outcome")
    if raw in {"rows", "empty", "unevaluated"}:
        return str(raw)
    return None


def _alarm_section_warning(
    tried: list[str],
    results: dict[str, tuple[bool, str, int | None, bool | None]],
    foreign: list[str],
    outcome: str | None = None,
) -> tuple[str, str] | None:
    """One unevaluated hint for an alarm chain that accepted no table.

    ``tried`` are blank or rejected names still declared in ``inputs``.
    ``foreign`` are successful outputs the parser refused as alarm text.
    ``outcome`` ``rows`` or ``empty`` is a real table or a valid zero and
    stays silent. ``unevaluated`` does not treat a trailing blank success as
    coverage. Without ``outcome``, a declared command with payload stays
    silent, which keeps the Huawei blank-output rule. Rejected, blank, and
    invalid successes share one warning so a later non-table success is not
    dropped, and a chain that did execute a command is not described as
    every command failing.
    """
    label = _SECTION_LABELS["alarms"]
    if outcome in {"rows", "empty"}:
        return None
    forced = outcome == "unevaluated"
    invalid = [name for name in foreign if name not in tried]
    if not invalid:
        if forced:
            message = _section_gap_message(label, tried, results)
        else:
            message = _uncovered_section_message(label, tried, results)
        if message is None:
            if not forced:
                return None
            message = f"{label}采集无可用输出，{label}状态未评估，不得当作正常。"
        return message, "meta_standard.json"
    # ``tried`` names are already present in ``results``.
    # An explicit unevaluated outcome already means none of this payload is
    # an alarm table. Without that field, payload still covers the section.
    if not forced and any(
        _command_has_payload(results[name][0], results[name][2], results[name][3])
        for name in tried
    ):
        return None
    failed, empty_ok = _split_failed_empty(tried, results)
    # Parser foreign text is an invalid table only when collect also succeeded.
    # An ok=false row is an execution failure even if leftover text was stored.
    # A foreign name may be absent from meta; that absence is not a ``tried`` gap.
    invalid_ok = [
        name for name in invalid if name not in results or results[name][0]
    ]
    failed_foreign = [name for name in invalid if name not in invalid_ok]
    if not failed and not empty_ok and not failed_foreign:
        return _foreign_alarm_message(label, invalid_ok), "alarms.json"
    order: list[str] = []
    seen: set[str] = set()
    for name in [*results, *tried, *invalid_ok, *failed_foreign]:
        if name in failed or name in empty_ok or name in invalid_ok or name in failed_foreign:
            if name not in seen:
                seen.add(name)
                order.append(name)
    clauses: list[str] = []
    for name in order:
        if name in failed or name in failed_foreign:
            clauses.append(f"{name} 失败{_error_detail(results[name][1])}")
        elif name in invalid_ok:
            clauses.append(f"{name} 成功但不是告警表或行无法解析")
        else:
            clauses.append(f"{name} 成功但为空")
    return (
        f"{label}采集无可用输出（{'，'.join(clauses)}），"
        f"{label}状态未评估，不得当作正常。"
    ), "meta_standard.json"


def _command_failure_warnings(
    warnings: list[dict[str, Any]],
    meta: Any,
    sections: list[tuple[str, list[str]]],
    sources: dict[str, str] | None = None,
    foreign_alarms: list[str] | None = None,
    alarm_outcome: str | None = None,
) -> None:
    """Section not evaluated: not the same as a successful empty command.

    Collect hands only ok outputs to the parser, so a timed-out or rejected
    optional command otherwise reads as "no alarms" / "no fan info". An
    earlier ok command with blank output does not cover a failed fallback
    the parser then selects. Blank means ``nonblank`` is false when that
    field is present, else ``bytes == 0`` on old meta. A recorded environment
    ``source`` means the parser consumed text (``environment_unparsed`` owns
    that case).
    """
    if not isinstance(meta, dict) or meta.get("success") is not True:
        return
    commands = meta.get("commands")
    if not isinstance(commands, list):
        return
    parsed_sources = sources or {}
    results: dict[str, tuple[bool, str, int | None, bool | None]] = {}
    for cmd in commands:
        if not isinstance(cmd, dict):
            continue
        name = str(cmd.get("name") or "").strip()
        if not name:
            continue
        ok = cmd.get("ok") is True
        if name not in results or ok:
            results[name] = (
                ok,
                str(cmd.get("error") or "").strip(),
                _command_nbytes(cmd),
                _command_nonblank(cmd),
            )
    # A flagged row counts only when the kept result for that name failed.
    unsupported = {
        str(cmd.get("name") or "").strip()
        for cmd in commands
        if isinstance(cmd, dict) and cmd.get("unsupported") is True
    }
    unsupported = {name for name in unsupported if name in results and not results[name][0]}
    for key, inputs in sections:
        if parsed_sources.get(key):
            continue
        tried = [name for name in inputs if name in results]
        label = _SECTION_LABELS[key]
        # Decide first whether the section has a gap at all. Only then may a
        # fully unsupported chain replace the ``command_failed`` wording.
        if key == "alarms":
            hinted = _alarm_section_warning(
                tried, results, foreign_alarms or [], alarm_outcome
            )
            if hinted is None:
                continue
            message, source_file = hinted
            invalid = [name for name in foreign_alarms or [] if name not in tried]
        else:
            gap = _uncovered_section_message(label, tried, results)
            if gap is None:
                continue
            message, source_file, invalid = gap, "meta_standard.json", []
        code = "command_failed"
        if not invalid:
            unsupported_message = _unsupported_section_message(
                label, tried, results, unsupported
            )
            if unsupported_message is not None:
                code = "capability_unsupported"
                message, source_file = unsupported_message, "meta_standard.json"
        _append_parse_warning(
            warnings,
            code=code,
            file=source_file,
            message=message,
        )


def _maybe_log_timestamp_warning(
    warnings: list[dict[str, Any]], alarms: dict[str, Any]
) -> None:
    """time_filter=none with non-empty log lines is not the same as no logs."""
    time_filter = str(alarms.get("time_filter") or "").strip()
    log_count = as_int(alarms.get("log_count"))
    if log_count is None:
        log_count = as_int(alarms.get("recent_log_count")) or 0
    if time_filter == "none" and log_count > 0:
        _append_parse_warning(
            warnings,
            code="log_timestamps_unparsed",
            file="alarms.json",
            message=(
                "日志行非空但时间戳全部解析失败，近 24h 样本已清零；"
                "与当日无日志不同。"
            ),
        )


def as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _first_text(*values: Any) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _as_tags(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def _load_inventory(
    root: Path, program_root: Path | None = None
) -> list[dict[str, Any]]:
    path = root / "docs" / "device-inventory.json"
    if not path.is_file() and program_root is not None:
        alt = Path(program_root) / "docs" / "device-inventory.json"
        if alt.is_file():
            path = alt
    data = _load_json(path)
    if not isinstance(data, list):
        return []
    return [row for row in data if isinstance(row, dict) and row.get("id")]


def _batch_from_summary(
    data: dict[str, Any], source: str, warnings: list[dict[str, Any]]
) -> ProfileBatch:
    devices = [row for row in (data.get("devices") or []) if isinstance(row, dict)]
    return ProfileBatch(
        present=True,
        source=source,
        eligible=as_int(data.get("eligible_count")),
        succeeded=as_int(data.get("succeeded_count")),
        failed=as_int(data.get("failed_count")),
        skipped=as_int(data.get("skipped_count")),
        started_at=data.get("started_at"),
        finished_at=data.get("finished_at"),
        devices=devices,
        parse_warnings=warnings,
    )


def _timestamp_text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _batch_from_device_meta(
    day_dir: Path, profile: str, warnings: list[dict[str, Any]]
) -> ProfileBatch:
    """Count only meta_<profile>.json. Do not invent summary device rows.

    Device-row status stays empty, so a directory with no summary status
    still renders as ``data``. Devices without this meta are not successes.
    """
    succeeded = 0
    failed = 0
    started: list[str] = []
    finished: list[str] = []
    saw_meta = False
    if day_dir.is_dir():
        for device_dir in _device_dirs(day_dir):
            path = device_dir / f"meta_{profile}.json"
            if not path.is_file():
                continue
            # LAN-172: the per-device read (_device_record) reports a damaged meta
            # file with its device id; reporting it here too gave a second,
            # id-less warning for the same file.
            meta = _read_json_object(path, [])
            if not isinstance(meta, dict):
                # The file is on disk, so this profile ran, but counts need a
                # readable object. Do not treat it as success.
                saw_meta = True
                continue
            stated = meta.get("profile")
            if stated is not None and str(stated).strip() and str(stated).strip() != profile:
                continue
            saw_meta = True
            if meta.get("success") is True:
                succeeded += 1
            else:
                # False, or a readable meta with no bool success: not a success.
                failed += 1
            started_at = _timestamp_text(meta.get("started_at"))
            finished_at = _timestamp_text(meta.get("finished_at"))
            if started_at:
                started.append(started_at)
            if finished_at:
                finished.append(finished_at)
    if not saw_meta:
        return ProfileBatch(present=False, parse_warnings=warnings)
    return ProfileBatch(
        present=False,
        incomplete=True,
        source=f"meta_{profile}.json",
        eligible=succeeded + failed,
        succeeded=succeeded,
        failed=failed,
        skipped=0,
        started_at=min(started) if started else None,
        finished_at=max(finished) if finished else None,
        parse_warnings=warnings,
    )


def _load_profile_batch(day_dir: Path, profile: str) -> ProfileBatch:
    named = day_dir / f"summary_{profile}.json"
    warnings: list[dict[str, Any]] = []
    data = _read_json_object(named, warnings) if named.is_file() else None
    if isinstance(data, dict):
        return _batch_from_summary(data, named.name, warnings)
    compat = _load_json(day_dir / "summary.json")
    if isinstance(compat, dict) and compat.get("profile") == profile:
        return _batch_from_summary(compat, "summary.json", warnings)
    return _batch_from_device_meta(day_dir, profile, warnings)


def _device_dirs(day_dir: Path) -> list[Path]:
    return sorted(
        (p for p in day_dir.iterdir() if p.is_dir() and not p.name.startswith(".")),
        key=lambda p: p.name,
    )


def _ordered_ids(
    inventory: list[dict[str, Any]],
    profiles: dict[str, ProfileBatch],
    device_dirs: list[Path],
) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()

    def add(device_id: Any) -> None:
        text = str(device_id or "").strip()
        if not text or text in seen:
            return
        seen.add(text)
        ids.append(text)

    for row in inventory:
        add(row.get("id"))
    for profile in PROFILES:
        for row in profiles[profile].devices:
            add(row.get("device_id"))
    for path in device_dirs:
        add(path.name)
    return ids


def _summary_row(
    profiles: dict[str, ProfileBatch], device_id: str, profile: str
) -> dict[str, Any] | None:
    for row in profiles[profile].devices:
        if str(row.get("device_id") or "") == device_id:
            return row
    return None


def _status_from_meta(meta: Any, profile: str) -> tuple[str, str]:
    """No summary for this profile: a readable meta decides ok / fail (LAN-125)."""
    if not isinstance(meta, dict):
        return "", ""
    stated = meta.get("profile")
    if stated is not None and str(stated).strip() and str(stated).strip() != profile:
        return "", ""
    if meta.get("success") is True:
        return "ok", ""
    error = _first_text(meta.get("error")) or f"meta_{profile}.json 未记录成功（批次汇总未写出）"
    return "fail", error


def _cfg_on_disk(root: Path, day: date, device_id: str) -> bool:
    path = backups_device_file(device_id, day, root)
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _build_device(
    device_id: str,
    *,
    day: date,
    root: Path,
    day_dir: Path,
    inventory_by_id: dict[str, dict[str, Any]],
    profiles: dict[str, ProfileBatch],
) -> DeviceRecord:
    inv = inventory_by_id.get(device_id, {})
    device_dir = day_dir / device_id
    has_dir = device_dir.is_dir()
    file_warnings: list[dict[str, Any]] = []
    identity = _read_json_object(device_dir / "identity.json", file_warnings) if has_dir else None
    meta_basic = (
        _read_json_object(device_dir / "meta_basic.json", file_warnings) if has_dir else None
    )
    meta_std = (
        _read_json_object(device_dir / "meta_standard.json", file_warnings) if has_dir else None
    )
    identity_map = identity if isinstance(identity, dict) else {}
    meta = meta_basic if isinstance(meta_basic, dict) else {}
    if not meta and isinstance(meta_std, dict):
        meta = meta_std

    statuses: dict[str, str | None] = {}
    status_sources: dict[str, str] = {}
    fail_messages: dict[str, str] = {}
    attempted = False
    metas = {"basic": meta_basic, "standard": meta_std}
    for profile in PROFILES:
        row = _summary_row(profiles, device_id, profile)
        status = str(row.get("status") or "").strip() if row else ""
        message = str(row.get("message") or "").strip() if row else ""
        source = "summary" if status else ""
        if not status and not profiles[profile].present:
            status, message = _status_from_meta(metas[profile], profile)
            source = "meta" if status else ""
        statuses[profile] = status or None
        if source:
            status_sources[profile] = source
        if status in ("ok", "fail"):
            attempted = True
        if status == "fail":
            fail_messages[profile] = message

    summary_host = ""
    summary_vendor = ""
    summary_ip = ""
    for profile in PROFILES:
        row = _summary_row(profiles, device_id, profile)
        if not row:
            continue
        summary_host = summary_host or _first_text(row.get("hostname"))
        summary_vendor = summary_vendor or _first_text(row.get("vendor"))
        summary_ip = summary_ip or _first_text(row.get("management_ip"))

    rec = DeviceRecord(
        device_id=device_id,
        hostname=_first_text(
            identity_map.get("hostname"),
            meta.get("hostname"),
            inv.get("hostname"),
            summary_host,
            device_id,
        ),
        management_ip=_first_text(inv.get("management_ip"), summary_ip, meta.get("management_ip")),
        vendor=_first_text(meta.get("vendor"), inv.get("vendor"), summary_vendor),
        role=_first_text(inv.get("role")),
        tags=_as_tags(inv.get("tags")),
        site=_first_text(inv.get("site")),
        device_type=_first_text(inv.get("device_type")),
        in_inventory=bool(inv),
        has_data_dir=has_dir,
        attempted=attempted,
        statuses=statuses,
        status_sources=status_sources,
        fail_messages=fail_messages,
        backup_applicable=has_dir or attempted,
        backup_on_disk=_cfg_on_disk(root, day, device_id),
        parse_warnings=file_warnings,
    )
    rec.backup_present = rec.backup_collected is True or rec.backup_on_disk

    if not has_dir:
        if rec.backup_applicable and not rec.backup_present:
            rec.backup_collected = False
        rec.backup_present = rec.backup_collected is True or rec.backup_on_disk
        return rec

    resources_path = device_dir / "resources.json"
    if resources_path.is_file():
        resources = _read_json_object(resources_path, rec.parse_warnings)
        if isinstance(resources, dict):
            cpu_raw = resources.get("cpu")
            mem_raw = resources.get("memory")
            cpu: dict[str, Any] = cpu_raw if isinstance(cpu_raw, dict) else {}
            mem: dict[str, Any] = mem_raw if isinstance(mem_raw, dict) else {}
            rec.cpu_percent = as_float(cpu.get("system_cpu_usage_percent"))
            rec.memory_percent = as_float(mem.get("memory_using_percent"))
    elif rec.statuses.get("basic") == "ok":
        _append_parse_warning(
            rec.parse_warnings,
            code="missing_file",
            file="resources.json",
            message="basic 采集成功但缺少 resources.json，CPU/内存未计入，不得当作资源正常。",
        )

    alarms_path = device_dir / "alarms.json"
    alarms: dict[str, Any] | None = None
    if alarms_path.is_file():
        alarms = _read_json_object(alarms_path, rec.parse_warnings)
        if isinstance(alarms, dict):
            rec.alarm_active_count = as_int(alarms.get("active_count"))
            samples = alarms.get("active_sample") or []
            if isinstance(samples, list):
                rec.alarm_samples = [str(s) for s in samples if str(s).strip()]
            events = alarms.get("recent_log_events")
            logs = events if isinstance(events, list) else alarms.get("recent_log_sample") or []
            if isinstance(logs, list):
                rec.recent_logs = [str(s) for s in logs if str(s).strip()]
            _maybe_log_timestamp_warning(rec.parse_warnings, alarms)
    elif rec.statuses.get("standard") == "ok":
        _append_parse_warning(
            rec.parse_warnings,
            code="missing_file",
            file="alarms.json",
            message="standard 采集成功但缺少 alarms.json，不得当作无告警/无日志。",
        )

    clock = _read_json_object(device_dir / "clock.json", rec.parse_warnings)
    if isinstance(clock, dict):
        if isinstance(clock.get("ntp_synchronized"), bool):
            rec.ntp_synchronized = clock["ntp_synchronized"]
        rec.ntp_detail = _first_text(clock.get("ntp_detail")) or None

    environment = _read_json_object(device_dir / "environment.json", rec.parse_warnings)
    if isinstance(environment, dict):
        rec.env_power_faults = _env_fault_ids(environment.get("power"))
        rec.env_fan_faults = _env_fault_ids(environment.get("fans"))
        for key, label in (
            ("temperature", "温度"),
            ("power", "电源"),
            ("fans", "风扇"),
        ):
            section = environment.get(key)
            if not isinstance(section, dict):
                continue
            source = section.get("source")
            if (
                isinstance(source, str)
                and source.strip()
                and as_int(section.get("count")) == 0
            ):
                _append_parse_warning(
                    rec.parse_warnings,
                    code="environment_unparsed",
                    file="environment.json",
                    message=(
                        f"{label}命令有输出（{source}）但未解析出任何条目，"
                        f"{label}状态未评估，不得当作正常。"
                    ),
                )
        temperature = environment.get("temperature")
        if isinstance(temperature, dict):
            rec.temperature_abnormal = as_int(temperature.get("abnormal"))
            rec.temperature_max_c = as_float(temperature.get("max_c"))

    _command_failure_warnings(
        rec.parse_warnings,
        meta_std,
        _declared_inputs(environment, alarms, clock),
        _environment_sources(environment),
        foreign_alarms=_foreign_alarm_names(alarms),
        alarm_outcome=_alarm_chain_outcome(alarms),
    )

    backup = _read_json_object(device_dir / "config_backup.json", rec.parse_warnings)
    if isinstance(backup, dict):
        rec.backup_collected = backup.get("collected") is True
    elif rec.backup_applicable and not rec.backup_on_disk:
        rec.backup_collected = False
    rec.backup_present = rec.backup_collected is True or rec.backup_on_disk

    return rec


def load_day(
    day: date, *, root: Path, program_root: Path | None = None
) -> DaySnapshot:
    """Read inventory + data/YYYY-MM-DD. Raises DayLoadError if the day dir is missing."""
    day_dir = data_day_dir(day, root)
    if not day_dir.is_dir():
        raise DayLoadError(f"data directory does not exist: {day_dir}")
    inventory = _load_inventory(root, program_root=program_root)
    inventory_by_id = {str(row["id"]): row for row in inventory}
    profiles = {profile: _load_profile_batch(day_dir, profile) for profile in PROFILES}
    dirs = _device_dirs(day_dir)
    devices = [
        _build_device(
            device_id,
            day=day,
            root=root,
            day_dir=day_dir,
            inventory_by_id=inventory_by_id,
            profiles=profiles,
        )
        for device_id in _ordered_ids(inventory, profiles, dirs)
    ]
    apply_backup_continuity(devices, day=day, root=root)
    return DaySnapshot(
        day=day,
        root=root,
        day_dir=day_dir,
        inventory=inventory,
        inventory_by_id=inventory_by_id,
        profiles=profiles,
        devices=devices,
    )
