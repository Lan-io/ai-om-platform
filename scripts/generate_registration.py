#!/usr/bin/env python3
"""
Generate reports/YYYY-MM-DD/registration.xlsx from inventory + optional day data.

Examples:
  python scripts/generate_registration.py
  python scripts/generate_registration.py --date 2026-08-20
  python scripts/generate_registration.py --date 2026-08-20 --inventory docs/device-inventory.json

Exit codes:
  0 — workbook written (missing data/ still writes all inventory rows)
  1 — other failure (e.g. cannot write the file)
  2 — argument / inventory / config error
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.registration import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
