#!/usr/bin/env python3
"""
Publish the cloud demo in one command (LAN-158): fresh sanitized data from aiom, optionally the
program package from HEAD, atomic switch on the cloud, self-check, keep only the newest version.

Run on the dev machine (needs OpenSSH with ControlMaster: macOS / Linux) with ssh hosts
``aiom`` and ``cloud`` configured. Never uploads the repo inventory, config/, keys or raw data.

Examples:
  python scripts/publish_demo.py --dry-run
  python scripts/publish_demo.py
  python scripts/publish_demo.py --with-app
  python scripts/publish_demo.py --with-app --migrate-app-dir      # once, first release layout

Exit codes:
  0 — published and self-check passed (older versions deleted)
  2 — invalid arguments or refused precondition (batch window, dirty tree, HEAD not on origin/main)
  3 — leak: the aiom scan or the local inventory recheck found an identifier; nothing published
  4 — remote failure; after the switch the cloud is rolled back and nothing is deleted

Runbook: docs/ops-cloud-demo.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.demo.publish import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(repo=_PROJECT_ROOT))
