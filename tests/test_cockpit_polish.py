"""LAN-53 cockpit UI polish: date through + layout, no Node runtime."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
_TESTS = Path(__file__).resolve().parent
_FRONTEND = _ROOT / "frontend" / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.cockpit.index import SCHEMA_VERSION  # noqa: E402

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


def _frontend_text() -> str:
    chunks: list[str] = []
    for path in _FRONTEND.rglob("*"):
        if path.suffix in {".ts", ".tsx", ".css"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


class TestDateThroughNav(unittest.TestCase):
    def test_shell_date_input_and_sidebar_keeps_query(self) -> None:
        shell = (_FRONTEND / "components" / "Shell.tsx").read_text(encoding="utf-8")
        date_ts = (_FRONTEND / "nav" / "date.ts").read_text(encoding="utf-8")
        self.assertIn('type="date"', shell)
        self.assertIn("withDate", shell)
        self.assertIn('withDate("/", date)', shell)
        self.assertIn('withDate("/day", date)', shell)
        self.assertIn("从矩阵或当日表点入", shell)
        self.assertNotIn('to: "/device"', shell)
        self.assertNotIn('to={withDate("/device"', shell)
        self.assertIn("nextParams.set(\"date\"", shell)
        self.assertIn("isIsoDate", date_ts)
        self.assertIn("apiQuery", date_ts)

    def test_cross_page_links_carry_date(self) -> None:
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        day = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        device = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        matrix = (_FRONTEND / "components" / "HistoryMatrix.tsx").read_text(
            encoding="utf-8"
        )
        table = (_FRONTEND / "components" / "DayDeviceTable.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("dayHref(date)", dashboard)
        self.assertIn("dashboardHref", day)
        self.assertIn("dayHref", device)
        self.assertIn("deviceHref(device.device_id, history.end)", matrix)
        self.assertIn("deviceHref(device.device_id, day)", matrix)
        self.assertIn("deviceHref(device.device_id, date || device.date)", table)


class TestFirstScreenLayout(unittest.TestCase):
    def test_main_fills_window_matrix_not_capped(self) -> None:
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        tokens = (_FRONTEND / "styles" / "tokens.css").read_text(encoding="utf-8")
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        self.assertIn("--nav-width: 12rem", tokens)
        self.assertNotIn("max-width: 80rem", css)
        self.assertNotIn("max-height: 28rem", css)
        self.assertIn(".matrix-scroll", css)
        self.assertIn("min-height: 0", css)
        self.assertIn(".dashboard-top", css)
        self.assertIn("dashboard-top", dashboard)
        self.assertIn("BackupSummary", dashboard)
        self.assertIn("HistoryMatrix", dashboard)

    def test_matrix_has_eight_state_legend(self) -> None:
        matrix = (_FRONTEND / "components" / "HistoryMatrix.tsx").read_text(
            encoding="utf-8"
        )
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        self.assertIn("DISPLAY_STATUSES", matrix)
        self.assertIn("matrix-legend", matrix)
        self.assertIn("statusLabel(status)", matrix)
        self.assertIn(".matrix-legend", css)
        for status in DISPLAY_STATUSES:
            self.assertIn(f'"{status}"', (_FRONTEND / "dashboard" / "status.ts").read_text(encoding="utf-8"))

    def test_backup_is_one_line(self) -> None:
        backup = (_FRONTEND / "components" / "BackupSummary.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("backup-line", backup)
        self.assertNotIn("className=\"panel\"", backup)

    def test_forbidden_visuals_absent(self) -> None:
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        frontend = _frontend_text()
        self.assertNotIn("backdrop-filter", css)
        self.assertNotIn("box-shadow", css)
        self.assertNotIn("health-ring", frontend)
        self.assertNotIn("8765", frontend)
        self.assertNotIn("run_cockpit", frontend)
        self.assertNotIn("0.0.0.0", frontend)


class TestDayAndDeviceLayout(unittest.TestCase):
    def test_day_export_beside_filter_sticky_head(self) -> None:
        page = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        self.assertIn("day-toolbar", page)
        self.assertIn("DayExportBar", page)
        self.assertIn("DayFilterBar", page)
        export_at = page.index("<DayExportBar")
        table_at = page.index("<DayDeviceTable")
        self.assertLess(export_at, table_at)
        self.assertIn("position: sticky", css)
        self.assertIn(".day-table-head", css)
        self.assertIn("min-width: 46rem", css)
        self.assertIn("max-width: 1100px", css)

    def test_device_upper_and_trend_height(self) -> None:
        page = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        self.assertIn("device-upper", page)
        self.assertIn("DeviceIdentity", page)
        self.assertIn("DeviceDayStatus", page)
        self.assertIn("DeviceResources", page)
        self.assertIn("device-risk-scroll", page)
        self.assertIn("height: 16rem", css)
        self.assertIn(".device-risk-scroll", css)


class TestNoCollectSideChanges(unittest.TestCase):
    def test_schema_and_contract_untouched(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")
        frontend = _frontend_text()
        self.assertNotIn("analysis.json", frontend)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/data/", frontend))
        self.assertNotIn("Netmiko", frontend)
        self.assertNotIn("ntc-templates", frontend)


if __name__ == "__main__":
    unittest.main()
