"""Print the resolved data root (LAN-72). Used by scripts/_data_root.ps1.

Calls aion.config.resolve_data_root — do not re-parse YAML here.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.config import ConfigError, resolve_data_root  # noqa: E402


def main() -> int:
    try:
        print(resolve_data_root())
    except ConfigError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
