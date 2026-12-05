"""CLI orchestration: load_day → analyze → write analysis.json + HTML (+ optional MD)."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from aion.analysis import DayLoadError, analyze_day, load_day
from aion.analysis.load_day import collect_parse_warnings
from aion.config import PROJECT_ROOT, ConfigError, load_settings, resolve_data_root
from aion.license import enforce_license
from aion.thresholds import Thresholds, get_thresholds
from aion.paths import (
    daily_analysis_file,
    daily_inspection_file,
    daily_inspection_html_file,
)
from aion.report.renderer import render_html, render_markdown
from aion.storage import write_json


class ReportError(Exception):
    """Unrecoverable report input error (CLI exit code 2)."""


@dataclass
class ReportOutputs:
    analysis: Path
    html: Path
    markdown: Path | None = None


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
            "Generate daily inspection analysis.json and HTML from local "
            "data/YYYY-MM-DD JSON. Does not call a model. Does not collect."
        ),
        epilog=(
            "Exit codes: 0 = formal files written (missing JSON sections degrade); "
            "2 = invalid arguments, or data/YYYY-MM-DD does not exist. "
            "Formal deliverables: analysis.json + daily_inspection.html. "
            "Markdown is optional debug (default: also write)."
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
        help="Data-tree root containing data/ and reports/ (default: resolved data root)",
    )
    parser.add_argument(
        "--no-markdown",
        action="store_true",
        help="Do not write the debug daily_inspection.md",
    )
    return parser


def generate_daily_report(
    day: date,
    *,
    root: Path | None = None,
    generated_at: datetime | None = None,
    write_markdown: bool = True,
    settings: dict[str, Any] | None = None,
    thresholds: Thresholds | None = None,
) -> ReportOutputs:
    """Write analysis.json + HTML (and optional MD). Raises ReportError if no data dir."""
    cfg = settings
    data_root = root
    if data_root is None:
        if cfg is None:
            cfg = load_settings()
        data_root = resolve_data_root(cfg)
    # LAN-172: --root may be a split data root without docs/. load_day reads
    # <root>/docs first and falls back to the program root's inventory, instead of
    # silently treating every device as missing from the inventory.
    program_root = PROJECT_ROOT
    try:
        snapshot = load_day(day, root=data_root, program_root=program_root)
    except DayLoadError as exc:
        raise ReportError(str(exc)) from exc
    if thresholds is None:
        if cfg is None:
            cfg = load_settings()
        thresholds = get_thresholds(cfg)
    analysis = analyze_day(
        snapshot, generated_at=generated_at, thresholds=thresholds
    )
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    analysis_path = daily_analysis_file(day, data_root)
    html_path = daily_inspection_html_file(day, data_root)
    write_json(analysis_path, analysis)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(render_html(analysis), encoding="utf-8", newline="\n")
    md_path: Path | None = None
    if write_markdown:
        md_path = daily_inspection_file(day, data_root)
        md_path.write_text(render_markdown(analysis), encoding="utf-8", newline="\n")
    return ReportOutputs(analysis=analysis_path, html=html_path, markdown=md_path)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    day = args.date or date.today()
    root = args.root.resolve() if args.root is not None else None
    try:
        settings = load_settings()
        enforce_license(settings)
        outputs = generate_daily_report(
            day,
            root=root,
            write_markdown=not args.no_markdown,
        )
    except (ReportError, ConfigError) as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    print(f"[ok] analysis={outputs.analysis}")
    print(f"[ok] html={outputs.html}")
    if outputs.markdown is not None:
        print(f"[ok] markdown={outputs.markdown} (debug)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
