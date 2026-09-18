"""CLI: rebuild the local cockpit SQLite index. No HTTP, no model, no collect."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from aion.config import ConfigError, resolve_data_root
from aion.cockpit.index import parse_iso_date, rebuild_index


def _parse_cli_date(value: str) -> date:
    try:
        return parse_iso_date(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid date {value!r}, expected YYYY-MM-DD"
        ) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rebuild_cockpit_index.py",
        description=(
            "Rebuild the read-only cockpit SQLite index from local "
            "data/YYYY-MM-DD and reports/YYYY-MM-DD. Does not call a model. "
            "Does not collect. Does not start a web server."
        ),
        epilog=(
            "Exit codes: 0 = index written (missing days are recorded empty); "
            "2 = invalid arguments. "
            "Index path: data/cockpit.sqlite (gitignored)."
        ),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--date",
        type=_parse_cli_date,
        default=None,
        help="Rebuild only this YYYY-MM-DD (default: today)",
    )
    group.add_argument(
        "--all-days",
        action="store_true",
        help="Scan existing data/YYYY-MM-DD and reports/YYYY-MM-DD",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Data-tree root containing data/ and reports/ (default: resolved data root)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code in (0, 2):
            return int(code or 0)
        return 2

    if args.root is not None:
        root = args.root.resolve()
        if not root.is_dir():
            print(f"[error] --root is not a directory: {root}", file=sys.stderr)
            return 2
    else:
        try:
            root = resolve_data_root()
        except ConfigError as exc:
            print(f"[error] {exc}", file=sys.stderr)
            return 2

    try:
        result = rebuild_index(
            root,
            day=args.date,
            all_days=bool(args.all_days),
            now=datetime.now(),
        )
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2

    day_list = ",".join(d.isoformat() for d in result.days) or "(none)"
    print(f"[ok] index={result.index_path}")
    print(f"[ok] days={len(result.days)} {day_list}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
