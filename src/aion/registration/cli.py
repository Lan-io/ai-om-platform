"""CLI: inventory + optional day data → reports/YYYY-MM-DD/registration.xlsx."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.config import PROJECT_ROOT, ConfigError, load_settings, resolve_data_root
from aion.inventory import InventoryError
from aion.license import enforce_license
from aion.paths import registration_xlsx_file
from aion.registration.assemble import assemble_rows
from aion.registration.xlsx import write_registration_xlsx


def _parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def _resolve_config_path(config: Path | None) -> Path:
    if config is None:
        return PROJECT_ROOT / "config" / "settings.yaml"
    if config.is_absolute():
        return config
    return PROJECT_ROOT / config


def _inventory_path(
    settings: dict[str, Any],
    override: Path | None,
    root: Path,
) -> Path:
    if override is not None:
        return override if override.is_absolute() else root / override
    rel = settings.get("paths", {}).get("inventory", "docs/device-inventory.json")
    path = Path(rel)
    return path if path.is_absolute() else root / path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate reports/YYYY-MM-DD/registration.xlsx from device inventory "
            "and optional day data/. Does not call a model. Does not collect."
        ),
        epilog=(
            "Exit codes: 0 = workbook written; "
            "2 = inventory/config/argument error; 1 = other failure. "
            "Missing data/YYYY-MM-DD still writes all inventory rows "
            "(inspection columns = 无)."
        ),
    )
    parser.add_argument(
        "--date",
        type=_parse_date,
        default=None,
        help="Registration date YYYY-MM-DD (default: today)",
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
        "--root",
        type=Path,
        default=None,
        help="Data-tree root containing data/ backups/ reports/ (default: resolved data root)",
    )
    return parser


def generate_registration(
    day: date,
    *,
    root: Path | None = None,
    inventory_path: Path | None = None,
    settings: dict[str, Any] | None = None,
    generated_at: datetime | None = None,
) -> Path:
    """Assemble rows and write registration.xlsx. Raises InventoryError on bad list."""
    cfg = settings if settings is not None else load_settings()
    data_root = root if root is not None else resolve_data_root(cfg)
    inv_base = root if root is not None else PROJECT_ROOT
    # LAN-172: a split data root has no docs/; use the program root's inventory then.
    if inventory_path is None and root is not None and not _inventory_path(cfg, None, root).is_file():
        inv_base = PROJECT_ROOT
    inv = _inventory_path(cfg, inventory_path, inv_base)
    rows = assemble_rows(inv, day=day, root=data_root, settings=cfg)
    out = registration_xlsx_file(day, data_root)
    return write_registration_xlsx(out, rows, day=day, generated_at=generated_at)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    day = args.date or date.today()
    root = args.root.resolve() if args.root is not None else None
    try:
        if args.config is not None:
            config_path = _resolve_config_path(args.config)
            settings = load_settings(config_path)
        else:
            settings = load_settings() if root is None else {}
        enforce_license(settings)
        path = generate_registration(
            day,
            root=root,
            inventory_path=args.inventory,
            settings=settings,
        )
    except (InventoryError, ConfigError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 1
    print(f"[ok] registration={path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
