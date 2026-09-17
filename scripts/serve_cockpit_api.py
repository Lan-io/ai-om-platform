#!/usr/bin/env python3
"""
Serve the read-only cockpit JSON API and frontend/dist on 127.0.0.1.

Examples:
  python scripts/serve_cockpit_api.py
  python scripts/serve_cockpit_api.py --port 8766

Does not collect. Does not call a model. Does not bind 0.0.0.0.
There is no --host flag. Runtime does not invoke npm or Node.
Build the UI once with: cd frontend && npm install && npm run build

Exit codes:
  0 — server stopped
  2 — invalid arguments
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.serve import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
