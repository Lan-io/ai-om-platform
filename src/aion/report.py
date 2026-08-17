"""Build daily inspection markdown from local data/ JSON (no model calls)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.config import PROJECT_ROOT
from aion.paths import data_day_dir, daily_inspection_file

CPU_HIGH_PERCENT = 80.0
MEM_HIGH_PERCENT = 80.0
_PROFILES = ("basic", "standard")
_SUMMARY_COUNT_KEYS = (
    ("eligible", "eligible_count"),
    ("succeeded", "succeeded_count"),
    ("failed", "failed_count"),
    ("skipped", "skipped_count"),
)


class ReportError(Exception):
    """Unrecoverable report input error (CLI exit code 2)."""


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate reports/YYYY-MM-DD/daily_inspection.md from local "
            "data/YYYY-MM-DD JSON. Does not call a model. Does not collect."
        ),
        epilog=(
            "Exit codes: 0 = report written (missing JSON sections degrade to notes); "
            "2 = invalid arguments, or data/YYYY-MM-DD does not exist."
        ),
    )
    parser.add_argument(
        "--date",
        type=_parse_date,
        default=None,
        help="Data date directory YYYY-MM-DD (default: today)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Project root containing data/ and reports/ (default: inferred)",
    )
    return parser


def _load_json(path: Path) -> Any | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def _cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").replace("\r", "")


def _md_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = [
        "| " + " | ".join(_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(_cell(v) for v in row) + " |")
    return lines


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _load_inventory_map(root: Path) -> dict[str, dict[str, Any]]:
    path = root / "docs" / "device-inventory.json"
    data = _load_json(path)
    if not isinstance(data, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in data:
        if isinstance(row, dict) and row.get("id"):
            out[str(row["id"])] = row
    return out


def _device_dirs(day_dir: Path) -> list[Path]:
    dirs = [
        p
        for p in day_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".")
    ]
    return sorted(dirs, key=lambda p: p.name)


def _load_profile_summary(
    day_dir: Path, profile: str
) -> tuple[dict[str, Any] | None, str]:
    named = day_dir / f"summary_{profile}.json"
    data = _load_json(named)
    if isinstance(data, dict):
        return data, named.name
    compat = _load_json(day_dir / "summary.json")
    if isinstance(compat, dict) and compat.get("profile") == profile:
        return compat, "summary.json（兼容）"
    return None, ""


def _summary_device_index(
    summaries: dict[str, dict[str, Any] | None],
) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for summary in summaries.values():
        if not summary:
            continue
        for row in summary.get("devices") or []:
            if not isinstance(row, dict) or not row.get("device_id"):
                continue
            device_id = str(row["device_id"])
            prev = index.get(device_id, {})
            merged = dict(prev)
            for key in ("hostname", "vendor", "management_ip", "message"):
                if row.get(key) not in (None, "") and not merged.get(key):
                    merged[key] = row[key]
            index[device_id] = merged
    return index


def _device_label(
    device_id: str,
    device_dir: Path | None,
    inventory: dict[str, dict[str, Any]],
    summary_index: dict[str, dict[str, Any]],
) -> dict[str, str]:
    identity = _load_json(device_dir / "identity.json") if device_dir else None
    meta = None
    if device_dir is not None:
        meta = _load_json(device_dir / "meta_basic.json")
        if not isinstance(meta, dict):
            meta = _load_json(device_dir / "meta_standard.json")
    identity_map = identity if isinstance(identity, dict) else {}
    meta_map = meta if isinstance(meta, dict) else {}
    inv = inventory.get(device_id, {})
    summ = summary_index.get(device_id, {})
    hostname = (
        identity_map.get("hostname")
        or meta_map.get("hostname")
        or inv.get("hostname")
        or summ.get("hostname")
        or device_id
    )
    vendor = (
        meta_map.get("vendor")
        or inv.get("vendor")
        or summ.get("vendor")
        or ""
    )
    return {
        "device_id": device_id,
        "hostname": str(hostname),
        "vendor": str(vendor),
    }


def _fail_rows(
    summaries: dict[str, tuple[dict[str, Any] | None, str]],
    inventory: dict[str, dict[str, Any]],
    summary_index: dict[str, dict[str, Any]],
    day_dir: Path,
) -> list[list[str]]:
    rows: list[list[str]] = []
    for profile in _PROFILES:
        summary, _source = summaries[profile]
        if not summary:
            continue
        for item in summary.get("devices") or []:
            if not isinstance(item, dict) or item.get("status") != "fail":
                continue
            device_id = str(item.get("device_id") or "")
            if not device_id:
                continue
            device_dir = day_dir / device_id
            label = _device_label(
                device_id,
                device_dir if device_dir.is_dir() else None,
                inventory,
                summary_index,
            )
            hostname = item.get("hostname") or label["hostname"]
            vendor = item.get("vendor") or label["vendor"]
            message = item.get("message") or ""
            if profile:
                message = f"[{profile}] {message}".strip()
            rows.append([device_id, str(hostname), str(vendor), str(message)])
    return rows


def _resource_highlights(
    device_dir: Path, label: dict[str, str]
) -> list[list[Any]]:
    data = _load_json(device_dir / "resources.json")
    if not isinstance(data, dict):
        return []
    rows: list[list[Any]] = []
    cpu = _as_float((data.get("cpu") or {}).get("system_cpu_usage_percent"))
    mem = _as_float((data.get("memory") or {}).get("memory_using_percent"))
    if cpu is not None and cpu >= CPU_HIGH_PERCENT:
        rows.append(
            [
                label["device_id"],
                label["hostname"],
                label["vendor"],
                f"CPU {cpu:g}%",
            ]
        )
    if mem is not None and mem >= MEM_HIGH_PERCENT:
        rows.append(
            [
                label["device_id"],
                label["hostname"],
                label["vendor"],
                f"内存 {mem:g}%",
            ]
        )
    return rows


def render_daily_report(
    day: date,
    *,
    root: Path,
    generated_at: datetime | None = None,
) -> str:
    """Return markdown for one data day. Caller must ensure the day dir exists."""
    day_dir = data_day_dir(day, root)
    generated = generated_at or datetime.now()
    inventory = _load_inventory_map(root)
    summaries = {profile: _load_profile_summary(day_dir, profile) for profile in _PROFILES}
    summary_maps = {profile: pair[0] for profile, pair in summaries.items()}
    summary_index = _summary_device_index(summary_maps)
    device_dirs = _device_dirs(day_dir)

    lines: list[str] = [
        f"# 每日巡检报告 {day.isoformat()}",
        "",
        f"- 日期：{day.isoformat()}",
        f"- 生成时间：{generated.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 数据目录：`data/{day.isoformat()}/`",
        f"- 扫描设备目录：{len(device_dirs)} 台",
        "",
        "## 批次摘要",
        "",
    ]

    summary_rows: list[list[Any]] = []
    notes: list[str] = []
    for profile in _PROFILES:
        summary, source = summaries[profile]
        if not summary:
            notes.append(f"无 {profile} 批次（缺少 `summary_{profile}.json`）。")
            continue
        row: list[Any] = [profile, source]
        for _label, key in _SUMMARY_COUNT_KEYS:
            value = summary.get(key)
            row.append(value if value is not None else "—")
        started = summary.get("started_at") or "—"
        finished = summary.get("finished_at") or "—"
        row.append(f"{started} ~ {finished}")
        summary_rows.append(row)

    if summary_rows:
        lines.extend(
            _md_table(
                [
                    "profile",
                    "来源",
                    "eligible",
                    "succeeded",
                    "failed",
                    "skipped",
                    "时间",
                ],
                summary_rows,
            )
        )
        lines.append("")
    if notes:
        for note in notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.extend(["## 失败设备", ""])
    if not any(summaries[profile][0] for profile in _PROFILES):
        lines.append("无批次摘要，无法列出失败设备。")
        lines.append("")
    else:
        fails = _fail_rows(summaries, inventory, summary_index, day_dir)
        if fails:
            lines.extend(
                _md_table(
                    ["device_id", "hostname", "vendor", "message"],
                    fails,
                )
            )
            lines.append("")
        else:
            lines.append("无失败设备（批次中无 `status=fail`）。")
            lines.append("")

    lines.extend(
        [
            "## 资源与环境要点",
            "",
            (
                f"简单规则：CPU ≥ {CPU_HIGH_PERCENT:g}% 或内存 ≥ {MEM_HIGH_PERCENT:g}% "
                "视为偏高；`alarms.active_count > 0`；`clock.ntp_synchronized` 为 false；"
                "`environment.temperature.abnormal > 0`。"
            ),
            "",
        ]
    )

    resource_rows: list[list[Any]] = []
    alarm_rows: list[list[Any]] = []
    ntp_rows: list[list[Any]] = []
    temp_rows: list[list[Any]] = []
    backup_missing: list[list[Any]] = []
    resources_read = 0
    alarms_read = 0
    clocks_read = 0
    env_read = 0
    backups_read = 0

    for device_dir in device_dirs:
        label = _device_label(device_dir.name, device_dir, inventory, summary_index)
        if (device_dir / "resources.json").is_file():
            resources_read += 1
            resource_rows.extend(_resource_highlights(device_dir, label))

        alarms = _load_json(device_dir / "alarms.json")
        if isinstance(alarms, dict):
            alarms_read += 1
            active = _as_int(alarms.get("active_count"))
            if active is not None and active > 0:
                alarm_rows.append(
                    [
                        label["device_id"],
                        label["hostname"],
                        label["vendor"],
                        active,
                    ]
                )

        clock = _load_json(device_dir / "clock.json")
        if isinstance(clock, dict):
            clocks_read += 1
            if clock.get("ntp_synchronized") is False:
                ntp_rows.append(
                    [
                        label["device_id"],
                        label["hostname"],
                        label["vendor"],
                        clock.get("ntp_detail") or "ntp_synchronized=false",
                    ]
                )

        environment = _load_json(device_dir / "environment.json")
        if isinstance(environment, dict):
            env_read += 1
            temperature = environment.get("temperature") or {}
            abnormal = _as_int(temperature.get("abnormal")) if isinstance(temperature, dict) else None
            if abnormal is not None and abnormal > 0:
                temp_rows.append(
                    [
                        label["device_id"],
                        label["hostname"],
                        label["vendor"],
                        abnormal,
                        temperature.get("max_c"),
                    ]
                )

        backup = _load_json(device_dir / "config_backup.json")
        if isinstance(backup, dict):
            backups_read += 1
            if backup.get("collected") is not True:
                backup_missing.append(
                    [
                        label["device_id"],
                        label["hostname"],
                        label["vendor"],
                        "collected=false",
                    ]
                )
        else:
            backup_missing.append(
                [
                    label["device_id"],
                    label["hostname"],
                    label["vendor"],
                    "缺失 config_backup.json",
                ]
            )

    lines.append("### CPU / 内存偏高")
    lines.append("")
    if resources_read == 0:
        lines.append("无 resources 数据。")
    elif resource_rows:
        lines.extend(
            _md_table(
                ["device_id", "hostname", "vendor", "要点"],
                resource_rows,
            )
        )
    else:
        lines.append(
            f"未发现达到阈值的设备（已读 {resources_read} 份 `resources.json`）。"
        )
    lines.append("")

    lines.append("### 活跃告警")
    lines.append("")
    if alarms_read == 0:
        lines.append("无 alarms 数据。")
    elif alarm_rows:
        lines.extend(
            _md_table(
                ["device_id", "hostname", "vendor", "active_count"],
                alarm_rows,
            )
        )
    else:
        lines.append(f"无 active_count > 0 的设备（已读 {alarms_read} 份 `alarms.json`）。")
    lines.append("")

    lines.append("### NTP 未同步")
    lines.append("")
    if clocks_read == 0:
        lines.append("无 clock 数据。")
    elif ntp_rows:
        lines.extend(
            _md_table(
                ["device_id", "hostname", "vendor", "ntp_detail"],
                ntp_rows,
            )
        )
    else:
        lines.append(
            f"无 `ntp_synchronized=false` 的设备（已读 {clocks_read} 份 `clock.json`）。"
        )
    lines.append("")

    lines.append("### 温度异常")
    lines.append("")
    if env_read == 0:
        lines.append("无 environment 数据。")
    elif temp_rows:
        lines.extend(
            _md_table(
                ["device_id", "hostname", "vendor", "abnormal", "max_c"],
                temp_rows,
            )
        )
    else:
        lines.append(
            f"无 temperature.abnormal > 0 的设备（已读 {env_read} 份 `environment.json`）。"
        )
    lines.append("")

    lines.extend(["## 配置备份", ""])
    if not device_dirs:
        lines.append("无设备目录，无法检查配置备份。")
    elif backup_missing:
        lines.extend(
            _md_table(
                ["device_id", "hostname", "vendor", "说明"],
                backup_missing,
            )
        )
        lines.append("")
        lines.append(
            f"未备份或缺失：{len(backup_missing)} 台；"
            f"已读 `config_backup.json`：{backups_read} 份。"
        )
    else:
        lines.append(
            f"全部 {len(device_dirs)} 台 `config_backup.collected=true`"
            f"（已读 {backups_read} 份）。"
        )
    lines.append("")

    lines.extend(
        [
            "## 说明",
            "",
            "- 数据来自本地 JSON（`data/YYYY-MM-DD/` 下的批次摘要与单机产物）。",
            "- 本报告由脚本生成，未调用模型。",
            "",
        ]
    )
    return "\n".join(lines)


def generate_daily_report(
    day: date,
    *,
    root: Path | None = None,
    generated_at: datetime | None = None,
) -> Path:
    """Write reports/YYYY-MM-DD/daily_inspection.md. Raises ReportError if no data dir."""
    project_root = root or PROJECT_ROOT
    day_dir = data_day_dir(day, project_root)
    if not day_dir.is_dir():
        raise ReportError(f"data directory does not exist: {day_dir}")
    text = render_daily_report(day, root=project_root, generated_at=generated_at)
    out = daily_inspection_file(day, project_root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    day = args.date or date.today()
    root = args.root.resolve() if args.root is not None else PROJECT_ROOT
    try:
        path = generate_daily_report(day, root=root)
    except ReportError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    print(f"[ok] wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
