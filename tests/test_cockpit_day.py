"""LAN-52 day inspection presentation: source + API contract, no Node runtime."""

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

from aion.cockpit.api import dispatch  # noqa: E402
from aion.cockpit.cli import main as rebuild_main  # noqa: E402
from aion.cockpit.index import SCHEMA_VERSION, rebuild_index  # noqa: E402
from aion.cockpit.read_model import assemble_day  # noqa: E402

from test_cockpit_api import _inventory, _json_of, _normal_day, _write_json  # noqa: E402

MISSING_DAY_COPY = "该日无巡检数据"
EXPORT_MISSING_COPY = "该日无此归档"
EXPORT_HTML = "/export/daily_inspection.html"
EXPORT_XLSX = "/export/registration.xlsx"

DAY_FILTERS = ("all", "p0", "p1", "p2", "p3", "collect_failed")


def matches_day_filter(device: dict, filt: str) -> bool:
    if filt == "all":
        return True
    status = device.get("status") or ""
    risk = device.get("risk_level") or ""
    if filt == "p0":
        return risk == "P0" or status == "critical"
    if filt == "p1":
        return risk == "P1"
    if filt == "p2":
        return risk == "P2"
    if filt == "p3":
        return risk == "P3" or status == "info"
    if filt == "collect_failed":
        return status == "collect_failed"
    return False


def filter_day_devices(devices: list[dict], filt: str) -> list[dict]:
    return [row for row in devices if matches_day_filter(row, filt)]


def _frontend_text() -> str:
    chunks: list[str] = []
    for path in _FRONTEND.rglob("*"):
        if path.suffix in {".ts", ".tsx"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def _day_frontend_text() -> str:
    chunks: list[str] = []
    for path in [
        _FRONTEND / "pages" / "DayInspection.tsx",
        *(_FRONTEND / "day").glob("*.ts"),
        *(_FRONTEND / "components").glob("Day*.tsx"),
    ]:
        chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


class TestDayFilterSemantics(unittest.TestCase):
    def test_six_filters_match_contract(self) -> None:
        source = (_FRONTEND / "day" / "filter.ts").read_text(encoding="utf-8")
        self.assertIn('risk === "P0" || status === "critical"', source)
        self.assertIn('risk === "P1"', source)
        self.assertIn('risk === "P2"', source)
        self.assertIn('risk === "P3" || status === "info"', source)
        self.assertIn('status === "collect_failed"', source)
        self.assertNotIn('status === "collect_failed" || status === "critical"', source)
        for key in DAY_FILTERS:
            self.assertIn(f'"{key}"', source)

        fail_p1 = {"status": "collect_failed", "risk_level": "P1"}
        self.assertTrue(matches_day_filter(fail_p1, "all"))
        self.assertFalse(matches_day_filter(fail_p1, "p0"))
        self.assertTrue(matches_day_filter(fail_p1, "p1"))
        self.assertTrue(matches_day_filter(fail_p1, "collect_failed"))

        p0 = {"status": "critical", "risk_level": "P0"}
        self.assertTrue(matches_day_filter(p0, "p0"))
        self.assertFalse(matches_day_filter(p0, "collect_failed"))

        not_run = {"status": "not_run"}
        no_data = {"status": "no_data"}
        for filt in ("p0", "p1", "p2", "p3", "collect_failed"):
            self.assertFalse(matches_day_filter(not_run, filt))
            self.assertFalse(matches_day_filter(no_data, filt))
        self.assertTrue(matches_day_filter(not_run, "all"))
        self.assertTrue(matches_day_filter(no_data, "all"))

        p3 = {"status": "info", "risk_level": "P3"}
        self.assertTrue(matches_day_filter(p3, "p3"))
        p2 = {"status": "warning", "risk_level": "P2"}
        self.assertTrue(matches_day_filter(p2, "p2"))
        self.assertFalse(matches_day_filter(p2, "p0"))

    def test_normal_day_buckets_keep_fail_out_of_p0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            summary = assemble_day(root, date(2026, 9, 15))
            devices = [item.to_dict() for item in summary.devices]
            by_id = {row["device_id"]: row for row in devices}
            self.assertEqual(by_id["dev-fail"]["status"], "collect_failed")
            self.assertNotEqual(by_id["dev-fail"]["status"], "critical")
            p0_ids = {row["device_id"] for row in filter_day_devices(devices, "p0")}
            fail_ids = {
                row["device_id"] for row in filter_day_devices(devices, "collect_failed")
            }
            self.assertIn("dev-p0", p0_ids)
            self.assertNotIn("dev-fail", p0_ids)
            self.assertIn("dev-fail", fail_ids)
            self.assertNotIn("dev-p0", fail_ids)
            all_ids = {row["device_id"] for row in filter_day_devices(devices, "all")}
            self.assertIn("dev-missing", all_ids)
            self.assertNotIn("dev-missing", p0_ids)
            self.assertNotIn("dev-missing", fail_ids)
            p3_ids = {row["device_id"] for row in filter_day_devices(devices, "p3")}
            self.assertIn("dev-p3", p3_ids)
            p1_ids = {row["device_id"] for row in filter_day_devices(devices, "p1")}
            self.assertIn("dev-fail", p1_ids)


class TestDayPageContract(unittest.TestCase):
    def test_fetches_only_day_overview_export(self) -> None:
        page = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        export_ts = (_FRONTEND / "day" / "export.ts").read_text(encoding="utf-8")
        self.assertIn("/api/day", page)
        self.assertIn("/api/overview", page)
        self.assertIn(EXPORT_HTML, export_ts)
        self.assertIn(EXPORT_XLSX, export_ts)
        self.assertNotIn("待 P5T8", page)
        self.assertNotIn("<iframe", page.lower())
        self.assertNotIn("/api/history", page)
        self.assertNotIn("/api/device/", page)
        day_text = _day_frontend_text()
        self.assertNotIn("analysis.json", day_text)
        export_hits = re.findall(r"/export/[A-Za-z0-9._-]+", day_text)
        self.assertEqual(set(export_hits), {EXPORT_HTML, EXPORT_XLSX})
        frontend_text = _frontend_text()
        self.assertNotIn("analysis.json", frontend_text)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/data/", frontend_text))
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/raw/", frontend_text))
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/reports/", frontend_text))

    def test_device_detail_does_not_regress(self) -> None:
        device = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        self.assertNotIn("待 P5T7", device)
        self.assertIn("/api/device/", device)
        self.assertIn("/history", device)
        self.assertIn("UNKNOWN_DEVICE_COPY", device)
        self.assertNotIn("待 P5T8", device)

    def test_missing_day_copy_not_healthy(self) -> None:
        fmt = (_FRONTEND / "day" / "format.ts").read_text(encoding="utf-8")
        page = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        status_ts = (_FRONTEND / "dashboard" / "status.ts").read_text(encoding="utf-8")
        self.assertIn(f'MISSING_DAY_COPY', fmt)
        self.assertIn(MISSING_DAY_COPY, (_FRONTEND / "dashboard" / "format.ts").read_text(encoding="utf-8"))
        self.assertIn("isMissingDay", fmt)
        self.assertIn("MISSING_DAY_COPY", page)
        self.assertIn("dayIsMissing", page)
        self.assertNotIn("一切正常", page)
        self.assertIn('? status : "no_data"', status_ts)
        self.assertNotIn('? status : "healthy"', page)
        table = (_FRONTEND / "components" / "DayDeviceTable.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("cellStatusClass", table)
        self.assertIn("formatNullablePercent", (_FRONTEND / "day" / "format.ts").read_text(encoding="utf-8"))
        self.assertIn("NULL_COUNT_DISPLAY", fmt)

    def test_export_missing_copy(self) -> None:
        export_ts = (_FRONTEND / "day" / "export.ts").read_text(encoding="utf-8")
        bar = (_FRONTEND / "components" / "DayExportBar.tsx").read_text(encoding="utf-8")
        self.assertIn(f'EXPORT_MISSING_COPY = "{EXPORT_MISSING_COPY}"', export_ts)
        self.assertIn("export_missing", export_ts)
        self.assertIn("EXPORT_MISSING_COPY", bar)
        self.assertIn("exportHref", bar)
        self.assertNotIn("xlsxwriter", bar)
        self.assertNotIn("new Blob", bar)


class TestDayApiContractUnchanged(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")

    def test_missing_day_not_healthy_and_export_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            summary = assemble_day(root, date(2026, 1, 1))
            payload = summary.to_dict()
            self.assertEqual(payload["day_status"], "no_data")
            self.assertNotEqual(payload["day_status"], "healthy")
            self.assertFalse(payload["data_present"])
            self.assertFalse(payload["exports"]["daily_inspection_html"])
            self.assertFalse(payload["exports"]["registration_xlsx"])
            response = dispatch(root, "GET", "/api/day?date=2026-01-01")
            self.assertEqual(response.status, 200)
            body = _json_of(response)
            self.assertEqual(body["day_status"], "no_data")
            missing = dispatch(
                root, "GET", "/export/daily_inspection.html?date=2026-01-01"
            )
            self.assertEqual(missing.status, 404)
            self.assertEqual(_json_of(missing)["error"], "export_missing")
            self.assertNotEqual(missing.status, 500)
            forbidden = dispatch(
                root, "GET", "/export/daily_inspection.md?date=2026-01-01"
            )
            self.assertEqual(forbidden.status, 404)
            self.assertEqual(_json_of(forbidden)["error"], "not_found")

    def test_normal_day_export_only_two_archives(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            html = dispatch(
                root, "GET", "/export/daily_inspection.html?date=2026-09-15"
            )
            self.assertEqual(html.status, 200)
            xlsx = dispatch(
                root, "GET", "/export/registration.xlsx?date=2026-09-15"
            )
            self.assertEqual(xlsx.status, 200)
            overview = dispatch(root, "GET", "/api/overview?date=2026-09-15")
            self.assertEqual(overview.status, 200)
            day = dispatch(root, "GET", "/api/day?date=2026-09-15")
            self.assertEqual(day.status, 200)
            body = _json_of(day)
            self.assertIn("devices", body)
            self.assertTrue(body["exports"]["daily_inspection_html"])
            ok = next(row for row in body["devices"] if row["device_id"] == "dev-ok")
            self.assertEqual(ok["cpu_percent"], 12.0)
            self.assertIsNone(ok.get("memory_percent"))
            self.assertNotEqual(ok.get("memory_percent"), 0)


if __name__ == "__main__":
    unittest.main()
