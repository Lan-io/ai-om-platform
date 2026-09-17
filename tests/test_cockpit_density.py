"""LAN-54 dashboard density: labels, sidebar filter, six modules. No Node runtime."""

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
from aion.cockpit.read_model import assemble_day, assemble_history, assemble_overview  # noqa: E402

from test_cockpit_api import _inventory, _normal_day, _write_json  # noqa: E402

NULL_COUNT_DISPLAY = "—"


def _frontend_text() -> str:
    chunks: list[str] = []
    for path in _FRONTEND.rglob("*"):
        if path.suffix in {".ts", ".tsx", ".css"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def matrix_day_label(days: list[str], index: int) -> str:
    iso = days[index]
    parts = iso.split("-")
    if len(parts) != 3:
        return iso
    month = str(int(parts[1]))
    day = str(int(parts[2]))
    if index == 0:
        return f"{month}/{day}"
    prev = days[index - 1].split("-")
    if len(prev) == 3 and (prev[1] != parts[1] or prev[0] != parts[0]):
        return f"{month}/{day}"
    return day


def day_has_any_data(history: dict, day: str) -> bool:
    for device in history["devices"]:
        status = "no_data"
        for cell in device["cells"]:
            if cell["date"] == day:
                status = cell["status"]
                break
        if status != "no_data":
            return True
    return False


def collect_coverage(history: dict) -> tuple[int, int]:
    have = sum(1 for day in history["days"] if day_has_any_data(history, day))
    return have, len(history["days"])


def latest_data_date(history: dict) -> str | None:
    for day in reversed(history["days"]):
        if day_has_any_data(history, day):
            return day
    return None


def count_clock_unreliable(devices: list[dict]) -> int:
    ids: set[str] = set()
    for device in devices:
        if device.get("clock_unreliable") is True:
            ids.add(device["device_id"])
            continue
        if any(event.get("clock_unreliable") is True for event in device.get("risks") or []):
            ids.add(device["device_id"])
    return len(ids)


def count_parse_warning(devices: list[dict]) -> int:
    return sum(1 for device in devices if device.get("parse_warning") is True)


def count_over_threshold(devices: list[dict], cpu_limit: int = 80, mem_limit: int = 90) -> int:
    n = 0
    for device in devices:
        cpu = device.get("cpu_percent")
        mem = device.get("memory_percent")
        cpu_hit = isinstance(cpu, (int, float)) and cpu >= cpu_limit
        mem_hit = isinstance(mem, (int, float)) and mem >= mem_limit
        if cpu_hit or mem_hit:
            n += 1
    return n


class TestMatrixDayLabels(unittest.TestCase):
    def test_day_number_and_month_change(self) -> None:
        days = [f"2026-08-{d:02d}" for d in range(25, 32)] + [
            f"2026-09-{d:02d}" for d in range(1, 8)
        ]
        labels = [matrix_day_label(days, i) for i in range(len(days))]
        self.assertEqual(labels[0], "8/25")
        self.assertEqual(labels[1], "26")
        self.assertEqual(labels[6], "31")
        self.assertEqual(labels[7], "9/1")
        self.assertEqual(labels[8], "2")
        self.assertNotIn("08-25", labels)
        self.assertNotIn("09-01", labels)

    def test_same_month_span_only_first_column_has_month(self) -> None:
        days = [f"2026-09-{d:02d}" for d in range(4, 18)]
        labels = [matrix_day_label(days, i) for i in range(len(days))]
        self.assertEqual(labels[0], "9/4")
        self.assertEqual(labels[1], "5")
        self.assertEqual(labels[-1], "17")
        monthish = [item for item in labels if "/" in item]
        self.assertEqual(monthish, ["9/4"])

    def test_source_does_not_use_mm_dd_headers(self) -> None:
        labels = (_FRONTEND / "dashboard" / "matrixLabels.ts").read_text(encoding="utf-8")
        matrix = (_FRONTEND / "components" / "HistoryMatrix.tsx").read_text(
            encoding="utf-8"
        )
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        self.assertIn("matrixDayLabel", matrix)
        self.assertIn("matrixHeaderTitle", matrix)
        self.assertNotIn("shortDate", matrix)
        self.assertNotIn("${parts[1]}-${parts[2]}", labels)
        self.assertNotIn("writing-mode", css)
        self.assertNotIn("rotate(90", css)


class TestSidebarDensity(unittest.TestCase):
    def test_shell_has_day_meta_and_filters_not_device_hotlink(self) -> None:
        shell = (_FRONTEND / "components" / "Shell.tsx").read_text(encoding="utf-8")
        meta = (_FRONTEND / "components" / "NavDayMeta.tsx").read_text(encoding="utf-8")
        filters = (_FRONTEND / "components" / "NavMatrixFilters.tsx").read_text(
            encoding="utf-8"
        )
        tokens = (_FRONTEND / "styles" / "tokens.css").read_text(encoding="utf-8")
        density_src = (_FRONTEND / "dashboard" / "density.ts").read_text(encoding="utf-8")
        self.assertIn("NavDayMeta", shell)
        self.assertIn("NavMatrixFilters", shell)
        self.assertIn("sidebarDayLine", meta)
        self.assertIn("清单", meta)
        self.assertIn("失败", density_src)
        self.assertIn("站点", filters)
        self.assertIn("角色", filters)
        self.assertIn("最近有数据的一天", filters)
        self.assertIn("jumpToDate", filters)
        self.assertIn("toggleSite", filters)
        self.assertIn("toggleRole", filters)
        self.assertIn("从矩阵或当日表点入", shell)
        self.assertNotIn('to={withDate("/device"', shell)
        self.assertIn("--nav-width: 12rem", tokens)

    def test_filters_only_apply_to_matrix_rows(self) -> None:
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        day = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        density = (_FRONTEND / "dashboard" / "density.ts").read_text(encoding="utf-8")
        self.assertIn("filterHistoryDevices", dashboard)
        self.assertIn("filterHistoryDevices", density)
        self.assertNotIn("filterHistoryDevices", day)
        self.assertNotIn("filters.sites", day)


class TestSixModules(unittest.TestCase):
    def test_density_strip_has_exactly_six_modules(self) -> None:
        strip = (_FRONTEND / "components" / "DensityStrip.tsx").read_text(
            encoding="utf-8"
        )
        dashboard = (_FRONTEND / "pages" / "Dashboard.tsx").read_text(encoding="utf-8")
        css = (_FRONTEND / "styles" / "global.css").read_text(encoding="utf-8")
        self.assertIn("DensityStrip", dashboard)
        density_at = dashboard.index("<DensityStrip")
        matrix_at = dashboard.index("<HistoryMatrix")
        top_at = dashboard.index("dashboard-top")
        self.assertLess(top_at, density_at)
        self.assertLess(density_at, matrix_at)
        for title in (
            "采集完整度",
            "时钟不可信",
            "解析提示",
            "备份",
            "站点分布",
            "CPU ≥",
        ):
            self.assertIn(title, strip)
        self.assertEqual(strip.count("density-mod"), 6)
        self.assertIn("grid-template-columns: repeat(6", css)
        self.assertNotIn("health-ring", strip)
        self.assertNotIn("第七", strip)

    def test_display_thresholds_are_hardcoded_not_risk_engine(self) -> None:
        density = (_FRONTEND / "dashboard" / "density.ts").read_text(encoding="utf-8")
        strip = (_FRONTEND / "components" / "DensityStrip.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("CPU_DISPLAY_THRESHOLD = 80", density)
        self.assertIn("MEMORY_DISPLAY_THRESHOLD = 90", density)
        self.assertIn("CPU_DISPLAY_THRESHOLD", strip)
        self.assertNotIn("from \"../analysis", density)
        self.assertNotIn("get_thresholds", density)

    def test_null_counts_are_emdash_not_zero(self) -> None:
        density = (_FRONTEND / "dashboard" / "density.ts").read_text(encoding="utf-8")
        strip = (_FRONTEND / "components" / "DensityStrip.tsx").read_text(
            encoding="utf-8"
        )
        meta = (_FRONTEND / "components" / "NavDayMeta.tsx").read_text(encoding="utf-8")
        self.assertIn("NULL_COUNT_DISPLAY", strip)
        self.assertIn('NULL_COUNT_DISPLAY = "—"', (_FRONTEND / "dashboard" / "format.ts").read_text(encoding="utf-8"))
        self.assertIn("counts.failed === null", density)
        self.assertIn("formatNullableCount(overview.counts.inventory_total)", meta)
        self.assertNotIn("failed ?? 0", density)
        self.assertNotIn("failed || 0", density)


class TestCoverageAndLatestDayFromApi(unittest.TestCase):
    def test_schema_unchanged_and_history_has_site_role(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            history = assemble_history(root, date(2026, 9, 15), 14)
            self.assertEqual(len(history["days"]), 14)
            by_id = {row["device_id"]: row for row in history["devices"]}
            self.assertEqual(by_id["dev-ok"]["site"], "JYFWZX")
            self.assertEqual(by_id["dev-p0"]["role"], "core")
            have, total = collect_coverage(history)
            self.assertEqual(total, 14)
            self.assertEqual(have, 1)
            self.assertEqual(latest_data_date(history), "2026-09-15")
            self.assertTrue(day_has_any_data(history, "2026-09-15"))
            self.assertFalse(day_has_any_data(history, "2026-09-14"))

    def test_missing_day_coverage_zero_and_counts_null(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            overview = assemble_overview(root, date(2026, 1, 1))
            history = assemble_history(root, date(2026, 1, 1), 14)
            self.assertEqual(overview["day_status"], "no_data")
            self.assertIsNone(overview["counts"]["failed"])
            self.assertEqual(overview["counts"]["failed"], None)
            self.assertNotEqual(overview["counts"]["failed"], 0)
            have, total = collect_coverage(history)
            self.assertEqual(total, 14)
            self.assertEqual(have, 0)
            self.assertIsNone(latest_data_date(history))

    def test_day_module_counts_from_existing_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            summary = assemble_day(root, date(2026, 9, 15))
            payload = summary.to_dict()
            devices = payload["devices"]
            self.assertEqual(count_clock_unreliable(devices), 1)
            self.assertGreaterEqual(count_parse_warning(devices), 1)
            over = count_over_threshold(devices)
            self.assertGreaterEqual(over, 1)
            null_cpu = {"device_id": "x", "cpu_percent": None, "memory_percent": None}
            self.assertEqual(count_over_threshold([null_cpu]), 0)
            self.assertNotEqual(count_over_threshold([null_cpu]), 1)


class TestNoCollectSideChanges(unittest.TestCase):
    def test_forbidden_surfaces_absent(self) -> None:
        frontend = _frontend_text()
        self.assertNotIn("analysis.json", frontend)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/data/", frontend))
        self.assertNotIn("Netmiko", frontend)
        self.assertNotIn("ntc-templates", frontend)
        self.assertNotIn("8765", frontend)
        self.assertNotIn("run_cockpit", frontend)
        self.assertNotIn("0.0.0.0", frontend)
        self.assertNotIn("health-ring", frontend)
        self.assertEqual(SCHEMA_VERSION, "1")


if __name__ == "__main__":
    unittest.main()
