#!/usr/bin/env python3
"""
CLI: collect basic profile for a single device.

Exit codes:
  0 — success (all required commands collected)
  1 — connection or collection failure
  2 — argument / inventory / unsupported-vendor error

SSH key: each device must declare ``ssh_key`` (filename under ``~/.ssh/``)
in ``docs/device-inventory.json``. No global private-key path is used.

Example:
  python scripts/collect_basic.py --device-id dev-02
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

# Ensure src/ is on sys.path when run as a script
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.collect import collect_basic  # noqa: E402
from aion.config import inventory_path, load_settings  # noqa: E402
from aion.inventory import InventoryError  # noqa: E402


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="AI-OM-Platform basic profile collector (single device).",
    )
    parser.add_argument(
        "--device-id",
        required=True,
        help="Device id from docs/device-inventory.json (e.g. dev-02)",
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


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    config_path = args.config
    if config_path is None:
        config_path = _PROJECT_ROOT / "config" / "settings.yaml"
    elif not config_path.is_absolute():
        config_path = _PROJECT_ROOT / config_path

    try:
        settings = load_settings(config_path if config_path.is_file() else None)
        inv_path = inventory_path(settings, args.inventory)
        print(f"[info] device_id={args.device_id}")
        print(f"[info] inventory={inv_path}")
        print(f"[info] config={config_path if config_path.is_file() else '(defaults)'}")

        result = collect_basic(
            args.device_id,
            inventory_path=inv_path,
            settings=settings,
            day=args.date,
            project_root=_PROJECT_ROOT,
        )
    except InventoryError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"[error] unexpected: {exc}", file=sys.stderr)
        return 1

    meta = result.meta or {}
    for cmd in meta.get("commands", []):
        status = "OK" if cmd.get("ok") else "FAIL"
        req = "required" if cmd.get("required") else "optional"
        err = f" — {cmd['error']}" if cmd.get("error") else ""
        print(f"[cmd] {status:4} ({req}) {cmd.get('command')}{err}")

    if result.success:
        print(f"[ok] collection succeeded for {result.device_id}")
        print(f"[ok] raw_dir={meta.get('raw_dir')}")
        print(f"[ok] data_dir={meta.get('data_dir')}")
        return 0

    print(f"[fail] {result.message}", file=sys.stderr)
    if meta.get("raw_dir"):
        print(f"[fail] raw_dir={meta.get('raw_dir')}", file=sys.stderr)
    if meta.get("data_dir"):
        print(f"[fail] data_dir={meta.get('data_dir')}", file=sys.stderr)
    return int(result.exit_hint or 1)


if __name__ == "__main__":
    sys.exit(main())
