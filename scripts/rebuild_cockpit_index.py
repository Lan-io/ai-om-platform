#!/usr/bin/env python3
"""
Rebuild data/cockpit.sqlite from local data/ and reports/ day folders.

Examples:
  python scripts/rebuild_cockpit_index.py
  python scripts/rebuild_cockpit_index.py --date 2026-09-15
  python scripts/rebuild_cockpit_index.py --all-days

Exit codes:
  0 — index written (missing days are recorded empty)
  2 — invalid arguments
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
