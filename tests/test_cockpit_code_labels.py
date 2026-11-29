"""Ensure frontend CODE_LABEL stays aligned with backend risk and warning codes."""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SRC = ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis.alarm_text import _KIND_COPY  # noqa: E402  # pyright: ignore[reportPrivateUsage]

STATUS_TS = ROOT / "frontend" / "src" / "lib" / "status.ts"
RISK_ENGINE_PY = ROOT / "src" / "aion" / "analysis" / "risk_engine.py"
LOAD_DAY_PY = ROOT / "src" / "aion" / "analysis" / "load_day.py"


def _extract_code_label_keys(ts_path: Path) -> set[str]:
    source = ts_path.read_text(encoding="utf-8")
    match = re.search(
        r"export const CODE_LABEL:\s*Record<string,\s*string>\s*=\s*\{(?P<body>[^}]+)\}",
        source,
    )
    if match is None:
        raise AssertionError("CODE_LABEL block not found in frontend/src/lib/status.ts")
    return set(re.findall(r"^\s*([a-z0-9_]+)\s*:", match.group("body"), flags=re.MULTILINE))


def _extract_keyword_codes(py_path: Path, helper_name: str) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    codes: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id == helper_name:
            for kw in node.keywords:
                if (
                    kw.arg == "code"
                    and isinstance(kw.value, ast.Constant)
                    and isinstance(kw.value.value, str)
                ):
                    codes.add(kw.value.value)
    return codes


class TestCockpitCodeLabels(unittest.TestCase):
    def test_all_backend_risk_and_warning_codes_mapped(self) -> None:
        frontend_keys = _extract_code_label_keys(STATUS_TS)

        backend_codes: set[str] = set()
        backend_codes.update(_extract_keyword_codes(RISK_ENGINE_PY, "_risk"))
        backend_codes.update(_extract_keyword_codes(LOAD_DAY_PY, "_append_parse_warning"))
        # load_day passes these two through a variable (code=code), so the AST scan cannot see them.
        backend_codes.update({"command_failed", "capability_unsupported"})
        backend_codes.update(f"alarm_{kind}" for kind in _KIND_COPY)

        missing = sorted(backend_codes - frontend_keys)
        self.assertEqual(
            missing,
            [],
            f"Unmapped backend risk/warning codes in {STATUS_TS}: {missing}",
        )


if __name__ == "__main__":
    unittest.main()
