#!/usr/bin/env python3
"""
Generate reports/YYYY-MM-DD/analysis.json and daily_inspection.html.

Examples:
  python scripts/generate_daily_report.py
  python scripts/generate_daily_report.py --date 2026-08-17
  python scripts/generate_daily_report.py --date 2026-08-17 --no-markdown

Exit codes:
  0 — formal files written (missing JSON sections degrade to notes)
  2 — invalid arguments, or data/YYYY-MM-DD does not exist
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.report import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
