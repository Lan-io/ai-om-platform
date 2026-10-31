#!/usr/bin/env python3
"""
Access gate for the public cloud demo (LAN-156): nginx auth_request target.

Examples (on the cloud server):
  sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py set-code
  /opt/aion/venv/bin/python scripts/demo_gate.py serve --port 8767
  sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py unlock --ip 203.0.113.7
  sudo -u aion-gate /opt/aion/venv/bin/python scripts/demo_gate.py status

Binds 127.0.0.1 only. Stores a PBKDF2 hash of the code, never the code.
Two wrong codes lock the client address until `unlock`. Deployment: docs/ops-cloud-demo.md.
Does not collect, does not call a model, does not read the data root.

Exit codes:
  0 — ok / server stopped
  2 — invalid arguments, unreadable config or state
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_SRC = _PROJECT_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.demo.gate import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
