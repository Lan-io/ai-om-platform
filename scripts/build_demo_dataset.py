#!/usr/bin/env python3
"""
Build a sanitized cockpit demo data root from real field data (LAN-155).

Reads data/, reports/ and docs/device-inventory.json of the source data root only
(never raw/, backups/, config/ or SSH keys). Replaces hostnames, sites, IPs, MACs,
serials, accounts and paths; rebuilds the demo cockpit index; scans the output for
every original identifier; writes DEMO_MANIFEST.json only when the scan is clean.

Examples:
  python scripts/build_demo_dataset.py --out D:\\aion-demo
  python scripts/build_demo_dataset.py --out D:\\aion-demo --days 14
  python scripts/build_demo_dataset.py --out D:\\aion-demo --all-days --source D:\\aion-data
  python scripts/build_demo_dataset.py --out D:\\aion-demo --rerender-reports

--rerender-reports renders each day's report HTML from the sanitized analysis.json with the
current template; days whose analysis does not fit keep the sanitized original (printed as [warn]).

Does not collect, does not call a model, does not touch the source tree.
Deployment: docs/ops-cloud-demo.md.

Exit codes:
  0 — demo root written and leak scan clean
  2 — invalid arguments (bad paths, non-empty --out, missing inventory)
  3 — an original identifier survived; output removed, nothing to publish
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.demo.sanitize import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
