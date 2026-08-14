#!/usr/bin/env python3
"""H3C standard 候选命令点名（P2 T4）。

只读探测：从 inventory 取设备，用现有 Paramiko 会话层执行命令。
不实现 H3C standard 采集/解析，不改 collect --profile standard 行为。

示例:
  python scripts/probe_h3c_standard.py --device-id dev-01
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
    r"无法识别的命令|不完整的命令|错误的参数)",
    re.IGNORECASE,
)

# Skip obvious dictionary/help dumps (not current alarms / not a sample).
_TOO_LARGE_BYTES = 80_000

DEFAULT_FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "h3c_s10506_standard"

# Task-listed candidates + limited fallbacks. All optional.
PROBES: list[dict[str, Any]] = [
    {"name": "device", "candidates": ["display device"], "log_like": False},
    {
        "name": "irf",
        "candidates": [
            "display irf",
            "display irf topology",
            "display irf configuration",
        ],
        "log_like": False,
    },
    {
        "name": "power",
        "candidates": ["display power", "display power-supply"],
        "log_like": False,
    },
    {"name": "fan", "candidates": ["display fan"], "log_like": False},
    {
        "name": "environment",
        "candidates": ["display environment", "display temperature"],
        "log_like": False,
    },
    {
        "name": "alarm",
        # Prefer current/active; never probe "display alarm information" (dictionary).
        "candidates": [
            "display alarm",
            "display alarm current",
            "display current-alarm",
        ],
        "log_like": False,
    },
    {
        "name": "logbuffer",
        "candidates": [
            "display logbuffer size 50",
            "display logbuffer",
        ],
        "log_like": True,
    },
    {"name": "clock", "candidates": ["display clock"], "log_like": False},
    {
        "name": "ntp",
        "candidates": ["display ntp status", "display ntp-service status"],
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
    if vendor != "H3C":
        raise SystemExit(
            f"[error] this probe is H3C-only; inventory vendor={vendor!r} "
            f"for {device_id}"
        )

    key_path = resolve_device_ssh_key(device)
    ssh_cfg = settings.get("ssh", {})
    host = device["management_ip"]
    username = device["username"]
    port = int(device.get("ssh_port") or 22)

    print(f"[info] device_id={device_id}")
    print(f"[info] hostname={device.get('hostname')} vendor={vendor} model={device.get('model')}")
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
                if attempt.result == "success":
                    row.winner = attempt
                    break
            rows.append(row)

        log_row = next((r for r in rows if r.name == "logbuffer"), None)
        if log_row is not None and log_row.winner is not None:
            extra_cmd = "display logbuffer starttime"
            print("\n======== logbuffer starttime (optional) ========")
            print(f"[run] {extra_cmd}  (timeout={log_timeout:.0f}s)")
            extra = _run_command(client, extra_cmd, timeout=log_timeout)
            log_row.extra.append(extra)
            print(
                f"[{extra.result}] {extra.command}  "
                f"lines={extra.lines} bytes={extra.bytes} {extra.elapsed_s:.1f}s"
                + (f"  {extra.detail}" if extra.detail else "")
            )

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

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines: list[str] = [
        f"# H3C S10506 standard 命令点名结果（{device_id}）",
        "",
        f"- 设备：`{device_id}`（从 `docs/device-inventory.json` 读取）",
        f"- 探测时间：{now}",
        "- 会话层：现有 `src/aion/ssh/`（Paramiko），只读账号 nmclaw",
        "- **本轮不实现** H3C standard 采集/解析；`collect --profile standard` 对 H3C 仍为未实现",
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
            include, req, why = "否/待其他机型", "optional", f"本机 {last.result}"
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
    log_row = next((r for r in rows if r.name == "logbuffer"), None)
    if log_row is None:
        lines.append("- 未探测 logbuffer")
    elif log_row.winner is None:
        last = log_row.attempts[-1]
        lines.append(f"- logbuffer 未成功：`{last.command}` → {last.result}")
    else:
        w = log_row.winner
        lines.append(
            f"- `{w.command}` 成功，约 {w.lines} 行 / {w.bytes} 字节，{w.elapsed_s:.1f}s"
        )
        for att in log_row.extra:
            lines.append(
                f"- starttime 试探：`{att.command}` → {att.result}"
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
        description="Probe H3C standard candidate commands (read-only, no collect)."
    )
    parser.add_argument("--device-id", default="dev-01")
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
