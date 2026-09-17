"""LAN-50 dashboard presentation: source + API contract, no Node runtime."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_TESTS = Path(__file__).resolve().parent
_FRONTEND = _ROOT / "frontend" / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.cockpit.index import SCHEMA_VERSION, rebuild_index  # noqa: E402
from aion.cockpit.read_model import assemble_history, assemble_overview  # noqa: E402

from test_cockpit_api import _inventory, _normal_day, _write_json  # noqa: E402

DISPLAY_STATUSES = (
    "healthy",
    "info",
    "parse_warning",
    "warning",
    "critical",
    "collect_failed",
    "not_run",
    "no_data",
)
NULL_COUNT_DISPLAY = "—"
MISSING_DAY_COPY = "该日无巡检数据"


def format_nullable_count(value: int | None) -> str:
    if value is None:
        return NULL_COUNT_DISPLAY
    return str(value)


def is_missing_day(day_status: str, data_present: bool) -> bool:
    return day_status == "no_data" or data_present is False


def cell_status_class(status: str) -> str:
    key = status if status in DISPLAY_STATUSES else "no_data"
    return f"cell-status-{key}"


class TestDashboardTokensAndClasses(unittest.TestCase):
    def test_eight_status_tokens_and_cell_classes(self) -> None:
        tokens = (_FRONTEND / "styles" / "tokens.css").read_text(encoding="utf-8")
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        status_ts = (_FRONTEND / "dashboard" / "status.ts").read_text(encoding="utf-8")
        for status in DISPLAY_STATUSES:
            token = f"--status-{status}"
            self.assertIn(token, tokens, msg=token)
            class_name = f".cell-status-{status}"
            self.assertIn(class_name, css, msg=class_name)
            self.assertIn(f"var({token})", css, msg=f"{class_name} color")
            self.assertIn(f'"{status}"', status_ts)
            self.assertIn(f"cell-status-${{key}}", status_ts)
        self.assertIn('const key = isDisplayStatus(status) ? status : "no_data"', status_ts)
        self.assertNotIn('? status : "healthy"', status_ts)

    def test_unknown_status_is_no_data_not_healthy(self) -> None:
        self.assertEqual(cell_status_class("no_data"), "cell-status-no_data")
        self.assertEqual(cell_status_class("mystery"), "cell-status-no_data")
        self.assertNotEqual(cell_status_class("mystery"), "cell-status-healthy")
        self.assertNotEqual(cell_status_class("no_data"), "cell-status-healthy")


class TestDashboardNullAndMissingDay(unittest.TestCase):
    def test_null_high_risk_renders_emdash_not_zero(self) -> None:
        source = (_FRONTEND / "dashboard" / "format.ts").read_text(encoding="utf-8")
        overview = (_FRONTEND / "components" / "TodayOverview.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn('NULL_COUNT_DISPLAY = "—"', source)
        self.assertIn("value === null || value === undefined", source)
        self.assertNotIn("?? 0", source)
        self.assertIn("formatNullableCount(counts.high_risk)", overview)
        self.assertEqual(format_nullable_count(None), "—")
        self.assertNotEqual(format_nullable_count(None), "0")
        self.assertEqual(format_nullable_count(0), "0")

    def test_no_data_copy_is_not_healthy(self) -> None:
        format_ts = (_FRONTEND / "dashboard" / "format.ts").read_text(encoding="utf-8")
        overview = (_FRONTEND / "components" / "TodayOverview.tsx").read_text(
            encoding="utf-8"
        )
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        self.assertIn(f'MISSING_DAY_COPY = "{MISSING_DAY_COPY}"', format_ts)
        self.assertIn("MISSING_DAY_COPY", overview)
        self.assertIn("isMissingDay", dashboard)
        self.assertTrue(is_missing_day("no_data", True))
        self.assertTrue(is_missing_day("healthy", False))
        self.assertFalse(is_missing_day("healthy", True))
        self.assertNotIn("一切正常", overview)
        self.assertNotIn("一切正常", dashboard)


class TestDashboardUsesLan48Only(unittest.TestCase):
    def test_dashboard_fetches_contract_endpoints(self) -> None:
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        cockpit = (_FRONTEND / "nav" / "cockpit.tsx").read_text(encoding="utf-8")
        self.assertIn("/api/overview", cockpit)
        self.assertIn("/api/history", cockpit)
        self.assertIn("/api/day", dashboard)
        self.assertIn('HISTORY_DAYS = "14"', cockpit)
        frontend_text = ""
        for path in _FRONTEND.rglob("*"):
            if path.suffix in {".ts", ".tsx"}:
                frontend_text += path.read_text(encoding="utf-8") + "\n"
        self.assertNotIn("analysis.json", frontend_text)
        self.assertNotIn("device_index", frontend_text)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/data/", frontend_text))

    def test_day_page_is_filled(self) -> None:
        device = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        day = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        self.assertNotIn("待 P5T7", device)
        self.assertNotIn("待 P5T8", day)
        self.assertIn("/api/day", day)
        self.assertIn("DayFilterBar", day)


class TestDashboardApiContractUnchanged(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")

    def test_missing_day_overview_null_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            overview = assemble_overview(root, date(2026, 1, 1))
            self.assertEqual(overview["day_status"], "no_data")
            self.assertIsNone(overview["counts"]["high_risk"])
            self.assertNotEqual(overview["counts"]["high_risk"], 0)
            self.assertEqual(
                format_nullable_count(overview["counts"]["high_risk"]),
                "—",
            )
            self.assertTrue(
                is_missing_day(overview["day_status"], overview["data_present"])
            )
            history = assemble_history(root, date(2026, 1, 1), 14)
            self.assertEqual(len(history["days"]), 14)
            statuses = {
                cell["status"]
                for device in history["devices"]
                for cell in device["cells"]
            }
            self.assertIn("no_data", statuses)
            self.assertNotIn("healthy", statuses)

    def test_normal_day_matrix_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            history = assemble_history(root, date(2026, 9, 15), 14)
            by_id = {row["device_id"]: row for row in history["devices"]}
            last = {cell["date"]: cell for cell in by_id["dev-ok"]["cells"]}
            self.assertEqual(last["2026-09-15"]["status"], "healthy")
            fail = {cell["date"]: cell for cell in by_id["dev-fail"]["cells"]}
            self.assertEqual(fail["2026-09-15"]["status"], "collect_failed")
            missing = {cell["date"]: cell for cell in by_id["dev-missing"]["cells"]}
            self.assertEqual(missing["2026-09-15"]["status"], "not_run")
            p0 = {cell["date"]: cell for cell in by_id["dev-p0"]["cells"]}
            self.assertEqual(p0["2026-09-15"]["status"], "critical")


if __name__ == "__main__":
    unittest.main()
