"""LAN-69 workbench behavior / contract tests. No SSH, no --all, no Playwright."""

from __future__ import annotations

import json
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
from aion.cockpit.index import SCHEMA_VERSION, rebuild_index  # noqa: E402

from test_cockpit_api import _inventory, _json_of, _normal_day, _write_json  # noqa: E402
from test_cockpit_day import DAY_FILTERS, filter_day_devices, matches_day_filter  # noqa: E402
from test_cockpit_device import align_history_points, is_clock_untrusted  # noqa: E402
from test_cockpit_quality import _quality_day  # noqa: E402

EXPORT_HTML = "/export/daily_inspection.html"
EXPORT_XLSX = "/export/registration.xlsx"
COUNT_KEYS = (
    "attempted",
    "inspected",
    "failed",
    "not_run",
    "high_risk",
    "info",
    "risk_total",
)
API_DATE_PATHS = (
    "/api/overview",
    "/api/day",
    "/api/history",
    "/api/device/dev-ok",
)


def _frontend_text() -> str:
    chunks: list[str] = []
    for path in _FRONTEND.rglob("*"):
        if path.suffix in {".ts", ".tsx"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def _read(*parts: str) -> str:
    return (_FRONTEND.joinpath(*parts)).read_text(encoding="utf-8")


def filter_history_devices(
    devices: list[dict],
    sites: list[str],
    roles: list[str],
) -> list[dict]:
    """Mirror frontend/src/dashboard/density.ts filterHistoryDevices."""
    rows: list[dict] = []
    for device in devices:
        if sites and (device.get("site") or "").strip() not in sites:
            continue
        if roles and (device.get("role") or "").strip() not in roles:
            continue
        rows.append(device)
    return rows


def device_recorded_time_label(device: dict) -> str:
    if device.get("clock_unreliable") is True:
        return "—"
    value = device.get("device_recorded_time")
    if value is None or value == "":
        return "—"
    return str(value)


class TestBehaviorApiDateAndMissingDay(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "2")

    def test_missing_date_query_defaults_to_today(self) -> None:
        today = date(2026, 9, 16)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root, today.isoformat())
            rebuild_index(root, day=today)
            for path in API_DATE_PATHS:
                response = dispatch(root, "GET", path, today=today)
                self.assertEqual(response.status, 200, msg=path)
                self.assertNotEqual(response.status, 500, msg=path)
                body = _json_of(response)
                if path == "/api/history":
                    self.assertEqual(body["end"], today.isoformat())
                    self.assertEqual(body["days"][-1], today.isoformat())
                else:
                    self.assertEqual(body["date"], today.isoformat(), msg=path)
            blank = dispatch(root, "GET", "/api/day?date=", today=today)
            self.assertEqual(blank.status, 200)
            self.assertEqual(_json_of(blank)["date"], today.isoformat())

    def test_invalid_date_is_structured_not_500(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            for raw in ("2026/09/15", "not-a-date", "2026-13-40", "15-09-2026"):
                for path in (
                    f"/api/overview?date={raw}",
                    f"/api/day?date={raw}",
                    f"/api/history?date={raw}",
                    f"/api/device/dev-ok?date={raw}",
                    f"{EXPORT_HTML}?date={raw}",
                ):
                    response = dispatch(root, "GET", path)
                    self.assertNotEqual(response.status, 500, msg=path)
                    self.assertLess(response.status, 500, msg=path)
                    body = _json_of(response)
                    self.assertEqual(body["error"], "invalid_date", msg=path)
                    self.assertEqual(response.status, 400, msg=path)

    def test_missing_day_status_and_null_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            for path in ("/api/overview?date=2026-01-01", "/api/day?date=2026-01-01"):
                response = dispatch(root, "GET", path)
                self.assertEqual(response.status, 200, msg=path)
                body = _json_of(response)
                self.assertEqual(body["day_status"], "no_data", msg=path)
                self.assertFalse(body["data_present"], msg=path)
                for key in COUNT_KEYS:
                    self.assertIsNone(body["counts"][key], msg=f"{path} {key}")
                    self.assertNotEqual(body["counts"][key], 0, msg=f"{path} {key}")
            device = dispatch(root, "GET", "/api/device/dev-ok?date=2026-01-01")
            self.assertEqual(device.status, 200)
            payload = _json_of(device)
            self.assertEqual(payload["status"], "no_data")
            self.assertNotEqual(payload["status"], "healthy")


class TestBehaviorApiUnknownDeviceAndExport(unittest.TestCase):
    def test_unknown_device_is_404_structured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            response = dispatch(root, "GET", "/api/device/no-such?date=2026-09-15")
            self.assertNotEqual(response.status, 500)
            self.assertEqual(response.status, 404)
            body = _json_of(response)
            self.assertEqual(body["error"], "unknown_device")
            self.assertNotEqual(body.get("status"), "healthy")
            page = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
            self.assertIn('err.code === "unknown_device"', page)
            self.assertIn("UNKNOWN_DEVICE_COPY", page)

    def test_export_only_two_archives_and_missing_does_not_leak(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            html = dispatch(root, "GET", f"{EXPORT_HTML}?date=2026-09-15")
            xlsx = dispatch(root, "GET", f"{EXPORT_XLSX}?date=2026-09-15")
            self.assertEqual(html.status, 200)
            self.assertEqual(xlsx.status, 200)
            forbidden = (
                "/raw/2026-09-15/dev-ok/display_version.txt",
                "/backups/2026-09-15/dev-ok.cfg",
                "/export/daily_inspection.md?date=2026-09-15",
                "/export/dev-ok.cfg?date=2026-09-15",
                "/export/../../../raw/2026-09-15/dev-ok/display_version.txt",
            )
            for path in forbidden:
                response = dispatch(root, "GET", path)
                self.assertEqual(response.status, 404, msg=path)
                self.assertNotIn(b"SECRET-RAW-BODY", response.body)
                self.assertNotIn(b"SECRET-CFG", response.body)
            missing = dispatch(root, "GET", f"{EXPORT_HTML}?date=2026-01-01")
            self.assertEqual(missing.status, 404)
            self.assertEqual(_json_of(missing)["error"], "export_missing")
            self.assertNotIn(b"SECRET-RAW-BODY", missing.body)
            self.assertNotIn(b"SECRET-CFG", missing.body)


class TestBehaviorLan71FieldsStillPresent(unittest.TestCase):
    def test_clock_parse_and_attempted_not_inspected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root)
            rebuild_index(root, day=date(2026, 9, 16))
            day_body = _json_of(dispatch(root, "GET", "/api/day?date=2026-09-16"))
            by_id = {row["device_id"]: row for row in day_body["devices"]}
            self.assertIs(by_id["dev-p0"]["clock_unreliable"], True)
            self.assertIs(by_id["dev-ok"]["clock_unreliable"], False)
            self.assertTrue(by_id["dev-parse"]["parse_warning"])
            self.assertEqual(len(by_id["dev-parse"]["parse_warnings"]), 2)
            self.assertEqual(day_body["counts"]["attempted"], 4)
            self.assertEqual(day_body["counts"]["inspected"], 2)
            self.assertNotEqual(day_body["counts"]["attempted"], day_body["counts"]["inspected"])
            device = _json_of(dispatch(root, "GET", "/api/device/dev-p0?date=2026-09-16"))
            self.assertIs(device["clock_unreliable"], True)
            self.assertNotIn("device_recorded_time", device)
            self.assertTrue(is_clock_untrusted(device))
            ok = _json_of(dispatch(root, "GET", "/api/device/dev-ok?date=2026-09-16"))
            self.assertEqual(ok["device_recorded_time"], "2026-09-16 08:01:00+08:00")
            self.assertFalse(is_clock_untrusted(ok))
            self.assertNotIn("deduction", json.dumps(day_body))


class TestBehaviorFrontendDateAndMatrix(unittest.TestCase):
    def test_three_pages_read_the_same_date_query(self) -> None:
        shell = _read("components", "Shell.tsx")
        dashboard = _read("pages", "Dashboard.tsx")
        day = _read("pages", "DayInspection.tsx")
        device = _read("pages", "DeviceDetail.tsx")
        date_ts = _read("nav", "date.ts")
        cockpit = _read("nav", "cockpit.tsx")
        for source in (shell, dashboard, day, device, cockpit):
            self.assertIn('params.get("date")', source)
        self.assertIn('withDate("/", date)', shell)
        self.assertIn('withDate("/day", date)', shell)
        self.assertIn("apiQuery(date)", dashboard)
        self.assertIn("apiQuery(date)", day)
        self.assertIn("apiQuery(date)", device)
        self.assertIn("apiQuery(date)", cockpit)
        self.assertIn('Empty date means "today"', date_ts)
        client = _read("api", "client.ts")
        self.assertIn("if (date)", client)
        self.assertIn('params.set("date", date)', client)

    def test_matrix_cell_goes_to_device_with_cell_date(self) -> None:
        matrix = _read("components", "HistoryMatrix.tsx")
        status = _read("dashboard", "status.ts")
        table = _read("components", "DayDeviceTable.tsx")
        self.assertIn("deviceHref(device.device_id, day)", matrix)
        self.assertIn("deviceHref(device.device_id, history.end)", matrix)
        self.assertIn("deviceHref(device.device_id, date || device.date)", table)
        self.assertIn(
            "return `/device/${encodeURIComponent(deviceId)}?date=${encodeURIComponent(date)}`",
            status,
        )
        self.assertNotIn("to={deviceHref(device.device_id)}", matrix)


class TestBehaviorFrontendFiltersAndExport(unittest.TestCase):
    def test_day_filters_match_current_ui(self) -> None:
        source = _read("day", "filter.ts")
        bar = _read("components", "DayFilterBar.tsx")
        self.assertEqual(
            DAY_FILTERS,
            ("all", "p0", "p1", "p2", "p3", "collect_failed"),
        )
        for key in DAY_FILTERS:
            self.assertIn(f'"{key}"', source)
        self.assertIn("DAY_FILTERS", bar)
        self.assertIn("全部", source)
        self.assertIn("采集失败", source)
        self.assertNotIn("parse_warning", DAY_FILTERS)
        self.assertNotIn('"parse_warning"', source)
        parse_only = {"status": "parse_warning", "parse_warning": True}
        self.assertTrue(matches_day_filter(parse_only, "all"))
        for filt in ("p0", "p1", "p2", "p3", "collect_failed"):
            self.assertFalse(matches_day_filter(parse_only, filt))
        fail_p1 = {"status": "collect_failed", "risk_level": "P1"}
        self.assertFalse(matches_day_filter(fail_p1, "p0"))
        self.assertTrue(matches_day_filter(fail_p1, "collect_failed"))
        self.assertTrue(matches_day_filter(fail_p1, "p1"))
        legend = _read("dashboard", "status.ts")
        self.assertIn('"parse_warning"', legend)
        self.assertIn("解析提示", legend)

    def test_site_role_filters_only_affect_home_matrix(self) -> None:
        dashboard = _read("pages", "Dashboard.tsx")
        day = _read("pages", "DayInspection.tsx")
        device = _read("pages", "DeviceDetail.tsx")
        density = _read("dashboard", "density.ts")
        self.assertIn("filterHistoryDevices", dashboard)
        self.assertIn("filterHistoryDevices(history.devices, filters.sites, filters.roles)", dashboard)
        self.assertIn("<HistoryMatrix history={history} devices={matrixDevices} />", dashboard)
        self.assertNotIn("filterHistoryDevices", day)
        self.assertNotIn("filters.sites", day)
        self.assertNotIn("filters.roles", day)
        self.assertNotIn("filterHistoryDevices", device)
        self.assertIn("if (sites.length > 0", density)
        self.assertIn("if (roles.length > 0", density)
        rows = [
            {"device_id": "a", "site": "JYFWZX", "role": "access"},
            {"device_id": "b", "site": "LT", "role": "core"},
            {"device_id": "c", "site": "JYFWZX", "role": "core"},
        ]
        self.assertEqual(
            [row["device_id"] for row in filter_history_devices(rows, ["LT"], [])],
            ["b"],
        )
        self.assertEqual(
            [row["device_id"] for row in filter_history_devices(rows, [], ["core"])],
            ["b", "c"],
        )
        self.assertEqual(
            [row["device_id"] for row in filter_history_devices(rows, ["JYFWZX"], ["core"])],
            ["c"],
        )
        unfiltered = [row["device_id"] for row in filter_history_devices(rows, [], [])]
        self.assertEqual(unfiltered, ["a", "b", "c"])

    def test_export_buttons_only_existing_archives(self) -> None:
        export_ts = _read("day", "export.ts")
        bar = _read("components", "DayExportBar.tsx")
        day_text = "\n".join(
            [
                _read("pages", "DayInspection.tsx"),
                export_ts,
                bar,
            ]
        )
        self.assertIn(EXPORT_HTML, export_ts)
        self.assertIn(EXPORT_XLSX, export_ts)
        self.assertIn("exportHref(kind, date)", bar)
        hits = set(re.findall(r"/export/[A-Za-z0-9._-]+", day_text))
        self.assertEqual(hits, {EXPORT_HTML, EXPORT_XLSX})
        frontend = _frontend_text()
        self.assertNotIn("/raw/", frontend)
        self.assertNotIn("/backups/", frontend)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/raw/", frontend))
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/backups/", frontend))


class TestBehaviorClockAxisAndNoPlaywright(unittest.TestCase):
    def test_untrusted_clock_does_not_drive_trend_axis(self) -> None:
        hist = _read("device", "history.ts")
        chart = _read("components", "DeviceTrendChart.tsx")
        clock = _read("device", "clock.ts")
        self.assertIn("Never use a device-reported clock", hist)
        self.assertIn("item.date", hist)
        self.assertIn("points.map((point) => point.date)", chart)
        self.assertIn("横轴为采集日", chart)
        self.assertNotIn("device_recorded_time", hist)
        self.assertNotIn("device_recorded_time", chart)
        self.assertIn("clock_unreliable === true", clock)
        days = ["2026-09-14", "2026-09-15", "2026-09-16"]
        history = [
            {
                "date": "2026-09-16",
                "status": "critical",
                "clock_unreliable": True,
                "device_recorded_time": "1999-01-01 00:00:00+08:00",
                "cpu_percent": 11,
            }
        ]
        points = align_history_points(days, history)
        self.assertEqual([point["date"] for point in points], days)
        self.assertNotIn("1999-01-01 00:00:00+08:00", [point["date"] for point in points])
        self.assertTrue(points[2]["clock_untrusted"])
        self.assertEqual(
            device_recorded_time_label(
                {
                    "clock_unreliable": True,
                    "device_recorded_time": "1999-01-01 00:00:00+08:00",
                }
            ),
            "—",
        )

    def test_no_playwright_and_no_runtime_node(self) -> None:
        req = (_ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        pkg = (_ROOT / "frontend" / "package.json").read_text(encoding="utf-8").lower()
        conventions = (_ROOT / "docs" / "conventions.md").read_text(encoding="utf-8")
        self.assertNotIn("playwright", req)
        self.assertNotIn("playwright", pkg)
        self.assertNotIn("cypress", pkg)
        self.assertNotIn("selenium", req)
        self.assertIn("禁止 pandas / matplotlib / playwright / weasyprint", conventions)
        frontend = _frontend_text()
        self.assertNotIn("analysis.json", frontend)
        self.assertNotIn("8765", frontend)
        self.assertNotIn("run_cockpit", frontend)
        self.assertNotIn("0.0.0.0", frontend)


class TestBehaviorDayBucketsFromApi(unittest.TestCase):
    def test_normal_day_filters_keep_fail_out_of_p0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            body = _json_of(dispatch(root, "GET", "/api/day?date=2026-09-15"))
            devices = body["devices"]
            p0_ids = {row["device_id"] for row in filter_day_devices(devices, "p0")}
            fail_ids = {
                row["device_id"] for row in filter_day_devices(devices, "collect_failed")
            }
            parse_ids = {
                row["device_id"]
                for row in devices
                if row.get("status") == "parse_warning"
            }
            self.assertIn("dev-p0", p0_ids)
            self.assertNotIn("dev-fail", p0_ids)
            self.assertIn("dev-fail", fail_ids)
            self.assertIn("dev-parse", parse_ids)
            self.assertNotIn("dev-parse", p0_ids)
            self.assertNotIn("dev-parse", fail_ids)


if __name__ == "__main__":
    unittest.main()
