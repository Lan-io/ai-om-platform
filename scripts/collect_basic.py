#!/usr/bin/env python3
"""
Compatibility wrapper for the unified collector.

Prefer:
  python scripts/collect.py --profile basic --device-id <id>
  python scripts/collect.py --profile basic --all

This script only injects ``--profile basic`` and forwards to the same entry.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cli import main as collect_main  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--profile" not in args:
        args = ["--profile", "basic", *args]
    print(
        "[warn] scripts/collect_basic.py is a compatibility wrapper; "
        "use scripts/collect.py --profile basic ...",
        file=sys.stderr,
    )
    return collect_main(args)


if __name__ == "__main__":
    sys.exit(main())
