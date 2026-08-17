#!/usr/bin/env python3
"""
Generate reports/YYYY-MM-DD/daily_inspection.md from local data JSON.

Examples:
  python scripts/generate_daily_report.py
  python scripts/generate_daily_report.py --date 2026-08-17

Exit codes:
  0 — report written (missing JSON sections degrade to notes, not a crash)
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
