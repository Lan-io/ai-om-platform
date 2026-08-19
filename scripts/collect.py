#!/usr/bin/env python3
"""
Unified collector entry.

Examples:
  python scripts/collect.py --profile basic --device-id dev-02
  python scripts/collect.py --profile standard --device-id dev-02
  python scripts/collect.py --profile basic --all

Exit codes:
  0 — all targeted devices succeeded
  1 — at least one collection failure
  2 — argument / inventory / config / unsupported-profile error
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
