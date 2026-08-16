#!/usr/bin/env python3
"""DPtech ADX standard 候选命令点名（P2 T8）。

只读探测：从 inventory 取 loadbalancer，用现有 Paramiko 会话层执行命令。
不实现 ADX standard 采集/解析，不改 collect --profile standard 行为，
不把 ADX 命令并入 LSW 表。

命令以《ADX3000 运维手册 v5.0》+ 实机为准，禁止套用 LSW 的
show vsm / show environment 假设。

示例:
  python scripts/probe_dptech_adx_standard.py --device-id dev-03
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.config import PROJECT_ROOT, inventory_path, load_settings
from aion.inventory import get_device, resolve_device_ssh_key
from aion.ssh.client import SSHClient, SSHError
from aion.storage import write_raw

_CLI_REJECTED_RE = re.compile(
    r"(unrecognized command|unknown command|wrong parameter|"
    r"incomplete command found|ambiguous command|too many parameters|"
    r"无法识别的命令|不完整的命令|错误的参数|invalid command|command not found)",
    re.IGNORECASE,
)

_TOO_LARGE_BYTES = 80_000

DEFAULT_FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "dptech_adx3000_standard"

# Handbook v5.0 ch.8 + 1.6. All optional. HA is hotbackup, not LSW VSM.
# stop_on_success=False: try every candidate (alarm / ntp expected reject).
PROBES: list[dict[str, Any]] = [
    {
        "name": "device",
        "candidates": ["show device"],
        "extras": [{"command": "show slot information"}],
        "log_like": False,
    },
    {
        "name": "ha",
        "candidates": [
            "show hotbackup state",
            "show hotbackup status",
            "show hotbackup",
            "show hotb_config",
        ],
        "extras": [
            {
                "command": "show hotbackup configuration",
                "save_as": "ha_config",
            }
        ],
        "log_like": False,
    },
    {
        "name": "stack",
        "candidates": ["show vsm", "show stack"],
        "log_like": False,
    },
    {
        "name": "power",
        "candidates": ["show environment power", "show power"],
        "log_like": False,
    },
    {
        "name": "fan",
        "candidates": ["show environment fan", "show fan"],
        "log_like": False,
    },
    {
        "name": "environment",
        "candidates": ["show environment", "show environment temperature"],
        "log_like": False,
    },
    {
        "name": "alarm",
        "candidates": [
            "show alarm",
            "show current-alarm",
            "show alarm current",
            "show event",
            "show warning",
        ],
        "stop_on_success": False,
        "log_like": False,
    },
    {
        "name": "log",
        # Content = syslog recent N. show logging is buffer stats only.
        "candidates": [
            "show logging syslog recent 50",
            "show logging syslog recent",
        ],
        "extras": [
            {"command": "show logging"},
            {"command": "show logging syslog"},
        ],
        "log_like": True,
    },
    {"name": "clock", "candidates": ["show clock"], "log_like": False},
    {
        "name": "ntp",
        # Not in ADX ops manual; still probe, do not invent.
        "candidates": ["show ntp status", "show ntp"],
        "stop_on_success": False,
        "log_like": False,
    },
]


@dataclass
class Attempt:
    command: str
    result: str
    detail: str = ""
    lines: int = 0
    bytes: int = 0
    elapsed_s: float = 0.0
    output: str = ""
    save_as: str | None = None


@dataclass
class ProbeRow:
    name: str
    attempts: list[Attempt] = field(default_factory=list)
    winner: Attempt | None = None
    extra: list[Attempt] = field(default_factory=list)


def _cli_rejected_message(output: str) -> str | None:
    if not output:
        return None
    sample = output.strip()
    if len(sample) > 800:
        return None
    if not _CLI_REJECTED_RE.search(sample):
        return None
    for ln in sample.splitlines():
        text = ln.strip()
        if _CLI_REJECTED_RE.search(text):
            return text[:200]
    return "CLI rejected command"


def _classify(output: str) -> tuple[str, str]:
    rejected = _cli_rejected_message(output)
    if rejected:
        return "reject", rejected
    size = len(output.encode("utf-8"))
    if size > _TOO_LARGE_BYTES:
        return "other", f"output too large for standard sample ({size} bytes); not saved"
    return "success", ""


def _run_command(client: SSHClient, command: str, *, timeout: float) -> Attempt:
    started = datetime.now()
    try:
        output = client.run(command, timeout=timeout)
    except SSHError as exc:
        elapsed = (datetime.now() - started).total_seconds()
        msg = str(exc)
        kind = "timeout" if "timed out" in msg.lower() else "other"
        return Attempt(
            command=command,
            result=kind,
            detail=msg[:300],
            elapsed_s=elapsed,
        )
    elapsed = (datetime.now() - started).total_seconds()
    kind, detail = _classify(output)
    encoded = output.encode("utf-8")
    return Attempt(
        command=command,
        result=kind,
        detail=detail,
        lines=output.count("\n") + (0 if output.endswith("\n") or not output else 1),
        bytes=len(encoded),
        elapsed_s=elapsed,
        output=output if kind == "success" else "",
    )


def probe_device(device_id: str) -> list[ProbeRow]:
    config_path = PROJECT_ROOT / "config" / "settings.yaml"
    settings = load_settings(config_path if config_path.is_file() else None)
    inv_path = inventory_path(settings, None)
    device = get_device(inv_path, device_id)
    vendor = str(device.get("vendor") or "")
    dtype = str(device.get("device_type") or "")
    if vendor != "DPtech":
        raise SystemExit(
            f"[error] this probe is DPtech-only; inventory vendor={vendor!r} "
            f"for {device_id}"
        )
    if dtype != "loadbalancer":
        raise SystemExit(
            f"[error] P2T8 probe is ADX/loadbalancer only; device_type={dtype!r} "
            f"for {device_id} (LSW uses probe_dptech_standard.py)"
        )

    key_path = resolve_device_ssh_key(device)
    ssh_cfg = settings.get("ssh", {})
    host = device["management_ip"]
    username = device["username"]
    port = int(device.get("ssh_port") or 22)

    print(f"[info] device_id={device_id}")
    print(
        f"[info] hostname={device.get('hostname')} vendor={vendor} "
        f"model={device.get('model')} device_type={dtype}"
    )
    print(f"[info] inventory={inv_path}")
    print(f"[info] ssh={username}@{host}:{port} key={key_path.name}")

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
    default_timeout = float(ssh_cfg.get("command_timeout", 60))
    log_timeout = float(ssh_cfg.get("config_command_timeout", 300))

    rows: list[ProbeRow] = []
    with SSHClient(**client_kwargs) as client:
        for spec in PROBES:
            name = str(spec["name"])
            timeout = log_timeout if spec.get("log_like") else default_timeout
            stop_on_success = bool(spec.get("stop_on_success", True))
            row = ProbeRow(name=name)
            print(f"\n======== {name} ========")
            for cmd in spec["candidates"]:
                print(f"[run] {cmd}  (timeout={timeout:.0f}s)")
                attempt = _run_command(client, cmd, timeout=timeout)
                row.attempts.append(attempt)
                print(
                    f"[{attempt.result}] {cmd}  "
                    f"lines={attempt.lines} bytes={attempt.bytes} "
                    f"{attempt.elapsed_s:.1f}s"
                    + (f"  {attempt.detail}" if attempt.detail else "")
                )
                if attempt.result == "success" and row.winner is None:
                    row.winner = attempt
                    if stop_on_success:
                        break
            for extra_spec in spec.get("extras") or []:
                if isinstance(extra_spec, str):
                    extra_cmd = extra_spec
                    extra_save: str | None = None
                else:
                    extra_cmd = str(extra_spec["command"])
                    extra_save = extra_spec.get("save_as")
                print(f"[run extra] {extra_cmd}  (timeout={timeout:.0f}s)")
                extra = _run_command(client, extra_cmd, timeout=timeout)
                extra.save_as = extra_save
                row.extra.append(extra)
                print(
                    f"[{extra.result}] {extra.command}  "
                    f"lines={extra.lines} bytes={extra.bytes} {extra.elapsed_s:.1f}s"
                    + (f"  {extra.detail}" if extra.detail else "")
                )
            rows.append(row)

    return rows


def write_fixtures_and_report(
    device_id: str,
    rows: list[ProbeRow],
    fixture_dir: Path,
) -> None:
    fixture_dir.mkdir(parents=True, exist_ok=True)
    for row in rows:
        if row.winner is None:
            continue
        dest = fixture_dir / f"{row.name}.txt"
        write_raw(dest, row.winner.output)
        print(f"[write] {dest.relative_to(PROJECT_ROOT)}  ({row.winner.bytes} bytes)")
        for extra in row.extra:
            if extra.result != "success" or not extra.save_as or not extra.output:
                continue
            extra_dest = fixture_dir / f"{extra.save_as}.txt"
            write_raw(extra_dest, extra.output)
            print(
                f"[write] {extra_dest.relative_to(PROJECT_ROOT)}  "
                f"({extra.bytes} bytes)"
            )

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines: list[str] = [
        f"# DPtech ADX3000 standard 命令点名结果（{device_id}）",
        "",
        f"- 设备：`{device_id}`（从 `docs/device-inventory.json` 读取）",
        f"- 探测时间：{now}",
        "- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw",
        "- 手册：`资料库/DPtech ADX3000系列应用交付平台运维手册v5.0（适用于C012软件版本）.pdf`",
        "- **本轮不实现** ADX standard 采集/解析；`collect --profile standard` 对 ADX 仍 exit 2",
        "- 禁止把本表并入 LSW standard；禁止改 basic",
        "",
        "## 对照表",
        "",
        "| name | 最终命令 | 结果 | 行数 / 字节 | 建议纳入首版 | required? | 依据 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        if row.winner is not None:
            final_cmd = f"`{row.winner.command}`"
            result = "success"
            size = f"{row.winner.lines} / {row.winner.bytes}"
            include, req, why = "是", "optional", "点名成功；机型差异保持 optional"
        else:
            last = row.attempts[-1]
            final_cmd = f"`{last.command}`"
            err = last.detail.replace("|", "/") if last.detail else ""
            result = f"{last.result}" + (f"（{err}）" if err else "")
            size = f"{last.lines} / {last.bytes}"
            include, req, why = "否", "optional", f"本机 {last.result}"
        lines.append(
            f"| {row.name} | {final_cmd} | {result} | {size} | {include} | {req} | {why} |"
        )

    lines.extend(["", "## 每条尝试明细", ""])
    for row in rows:
        lines.append(f"### {row.name}")
        lines.append("")
        for att in row.attempts:
            extra = f" — {att.detail}" if att.detail else ""
            lines.append(
                f"- `{att.command}` → **{att.result}** "
                f"({att.lines} lines, {att.bytes} bytes, {att.elapsed_s:.1f}s){extra}"
            )
        for att in row.extra:
            extra = f" — {att.detail}" if att.detail else ""
            lines.append(
                f"- （额外）`{att.command}` → **{att.result}** "
                f"({att.lines} lines, {att.bytes} bytes, {att.elapsed_s:.1f}s){extra}"
            )
        lines.append("")

    lines.extend(["## 日志体量", ""])
    log_row = next((r for r in rows if r.name == "log"), None)
    if log_row is None:
        lines.append("- 未探测 log")
    elif log_row.winner is None:
        last = log_row.attempts[-1]
        lines.append(f"- log 未成功：`{last.command}` → {last.result}")
    else:
        w = log_row.winner
        lines.append(
            f"- `{w.command}` 成功，约 {w.lines} 行 / {w.bytes} 字节，{w.elapsed_s:.1f}s"
        )
        for att in log_row.extra:
            lines.append(
                f"- 额外：`{att.command}` → {att.result}"
                + (f"（{att.detail}）" if att.detail else "")
            )
    lines.append("")
    lines.append("## fixtures")
    lines.append("")
    written = sorted(p.name for p in fixture_dir.glob("*.txt"))
    if written:
        for name in written:
            lines.append(f"- `{name}`")
    else:
        lines.append("- （无成功命令）")
    lines.append("")

    report = fixture_dir / "PROBE_RESULTS.md"
    report.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"[write] {report.relative_to(PROJECT_ROOT)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Probe DPtech ADX standard candidate commands (read-only)."
    )
    parser.add_argument("--device-id", default="dev-03")
    parser.add_argument("--fixture-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    fixture_dir = args.fixture_dir
    if fixture_dir is None:
        fixture_dir = DEFAULT_FIXTURE_DIR
    elif not fixture_dir.is_absolute():
        fixture_dir = PROJECT_ROOT / fixture_dir
    print(f"[info] fixture_dir={fixture_dir}")
    rows = probe_device(args.device_id)
    write_fixtures_and_report(args.device_id, rows, fixture_dir)
    ok = sum(1 for r in rows if r.winner is not None)
    print(f"\n[done] success={ok}/{len(rows)}")
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
