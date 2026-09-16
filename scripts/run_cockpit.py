#!/usr/bin/env python3
"""
Serve the local read-only cockpit Web UI.

Examples:
  python scripts/run_cockpit.py
  python scripts/run_cockpit.py --port 8765
  python scripts/run_cockpit.py --root PATH

Exit codes:
  0 — server stopped
  2 — invalid arguments or bind failure
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.web import serve_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(serve_main())
