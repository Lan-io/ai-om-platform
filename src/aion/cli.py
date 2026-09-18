"""Unified collection CLI (basic / standard; sequential batch)."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.collect import (
    BatchResult,
    CollectResult,
    DeviceOutcome,
    collect_batch,
    collect_one,
    require_profile,
)
from aion.config import PROJECT_ROOT, ConfigError, inventory_path, load_settings, resolve_data_root
from aion.inventory import InventoryError
from aion.license import enforce_license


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
            "AI-OM-Platform collector. Profiles: basic, standard (Huawei, H3C, DPtech LSW/ADX). "
            "Single device or sequential --all (inventory array order)."
        ),
    )
    parser.add_argument(
        "--profile",
        required=True,
        help="Collection profile (basic, standard)",
    )
    parser.add_argument(
        "--device-id",
        default=None,
        help="Collect one device id from docs/device-inventory.json",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="collect_all",
        help="Collect every eligible inventory device, sequentially",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop batch after the first failed device (default: continue)",
    )
    parser.add_argument(
        "--inventory",
        type=Path,
        default=None,
        help="Path to device-inventory.json (default: from settings / docs/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to settings.yaml (default: config/settings.yaml)",
    )
    parser.add_argument(
        "--date",
        type=_parse_date,
        default=None,
        help="Collection date directory YYYY-MM-DD (default: today)",
    )
    return parser


def _resolve_config_path(config: Path | None) -> Path:
    if config is None:
        return PROJECT_ROOT / "config" / "settings.yaml"
    if config.is_absolute():
        return config
    return PROJECT_ROOT / config


def _print_command_lines(result: CollectResult) -> None:
    meta = result.meta or {}
    for cmd in meta.get("commands", []):
        status = "OK" if cmd.get("ok") else "FAIL"
        req = "required" if cmd.get("required") else "optional"
        err = f" — {cmd['error']}" if cmd.get("error") else ""
        print(f"[cmd] {status:4} ({req}) {cmd.get('command')}{err}")


def _print_single_result(result: CollectResult) -> None:
    _print_command_lines(result)
    meta = result.meta or {}
    if result.success:
        print(f"[ok] collection succeeded for {result.device_id}")
        print(f"[ok] raw_dir={meta.get('raw_dir')}")
        print(f"[ok] data_dir={meta.get('data_dir')}")
        return
    print(f"[fail] {result.message}", file=sys.stderr)
    if meta.get("raw_dir"):
        print(f"[fail] raw_dir={meta.get('raw_dir')}", file=sys.stderr)
    if meta.get("data_dir"):
        print(f"[fail] data_dir={meta.get('data_dir')}", file=sys.stderr)


def _device_label(device: dict[str, Any]) -> str:
    return (
        f"{device.get('id')} {device.get('hostname') or '-'} "
        f"{device.get('vendor') or '-'} {device.get('management_ip') or '-'}"
    )


def _print_batch_summary(batch: BatchResult) -> None:
    print("")
    print("======== SUMMARY ========")
    print(f"[summary] profile={batch.profile} order=inventory-array fail_fast={batch.fail_fast}")
    print(
        f"[summary] eligible={batch.eligible_count} attempted={batch.attempted_count} "
        f"succeeded={batch.succeeded_count} failed={batch.failed_count} "
        f"skipped={batch.skipped_count}"
    )
    ok_ids = [o.device_id for o in batch.outcomes if o.status == "ok"]
    fail_rows = [o for o in batch.outcomes if o.status == "fail"]
    skipped = [o for o in batch.outcomes if o.status == "skipped"]
    pending = [o for o in batch.outcomes if o.status == "not_attempted"]
    if ok_ids:
        print(f"[summary] ok:   {', '.join(ok_ids)}")
    else:
        print("[summary] ok:   (none)")
    if fail_rows:
        print("[summary] fail:")
        for row in fail_rows:
            print(f"[summary]   - {row.device_id}: {row.message}")
    else:
        print("[summary] fail: (none)")
    if skipped:
        print("[summary] skipped:")
        for row in skipped:
            print(f"[summary]   - {row.device_id}: {row.message}")
    if pending:
        print("[summary] not attempted (--fail-fast):")
        for row in pending:
            print(f"[summary]   - {row.device_id}")
    if batch.summary_path:
        print(f"[summary] written={batch.summary_path}")
    if batch.success:
        print("[summary] result=OK")
    else:
        print("[summary] result=FAIL (one or more devices failed)")


def run_single(
    *,
    device_id: str,
    profile: str,
    inv_path: Path,
    settings: dict[str, Any],
    day: date | None,
) -> int:
    print(f"[info] profile={profile} device_id={device_id}")
    print(f"[info] inventory={inv_path}")
    result = collect_one(
        device_id,
        profile=profile,
        inventory_path=inv_path,
        settings=settings,
        day=day,
        project_root=resolve_data_root(settings),
    )
    _print_single_result(result)
    return int(result.exit_hint or (0 if result.success else 1))


def run_all(
    *,
    profile: str,
    inv_path: Path,
    settings: dict[str, Any],
    day: date | None,
    fail_fast: bool,
) -> int:
    print(f"[info] profile={profile} mode=all fail_fast={fail_fast}")
    print(f"[info] inventory={inv_path}")
    print("[info] order=inventory-array (single process, sequential)")

    def on_start(index: int, total: int, device: dict[str, Any]) -> None:
        print("")
        print(f"======== [{index}/{total}] {_device_label(device)} ========")

    def on_done(outcome: DeviceOutcome, result: CollectResult | None) -> None:
        if result is not None:
            _print_single_result(result)
        elif outcome.status == "fail":
            print(f"[fail] {outcome.device_id}: {outcome.message}", file=sys.stderr)

    batch = collect_batch(
        profile=profile,
        inventory_path=inv_path,
        settings=settings,
        day=day,
        project_root=resolve_data_root(settings),
        fail_fast=fail_fast,
        on_start=on_start,
        on_done=on_done,
    )
    _print_batch_summary(batch)
    return int(batch.exit_hint)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        profile = require_profile(args.profile)
    except InventoryError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    has_id = bool(args.device_id)
    if has_id == bool(args.collect_all):
        print(
            "[error] exactly one of --device-id or --all is required",
            file=sys.stderr,
        )
        return 2

    try:
        if args.config is not None:
            config_path = _resolve_config_path(args.config)
            settings = load_settings(config_path)
            print(f"[info] config={config_path}")
        else:
            default_cfg = PROJECT_ROOT / "config" / "settings.yaml"
            settings = load_settings()
            print(
                f"[info] config={default_cfg if default_cfg.is_file() else '(defaults)'}"
            )
        enforce_license(settings)
        inv_path = inventory_path(settings, args.inventory)
        if args.collect_all:
            return run_all(
                profile=profile,
                inv_path=inv_path,
                settings=settings,
                day=args.date,
                fail_fast=args.fail_fast,
            )
        return run_single(
            device_id=args.device_id,
            profile=profile,
            inv_path=inv_path,
            settings=settings,
            day=args.date,
        )
    except (InventoryError, ConfigError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"[error] unexpected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
