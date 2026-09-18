"""LAN-51 device detail presentation: source + API contract, no Node runtime."""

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
from aion.cockpit.read_model import assemble_device, assemble_device_history  # noqa: E402

from test_cockpit_api import _inventory, _json_of, _normal_day, _write_json  # noqa: E402

NULL_COUNT_DISPLAY = "—"
UNKNOWN_DEVICE_COPY = "清单或索引中无此设备"
CLOCK_UNTRUSTED_COPY = "时钟不可信"
MISSING_DAY_COPY = "该日无巡检数据"
HISTORY_DAYS = "14"


def format_nullable_percent(value: float | None) -> str:
    if value is None:
        return NULL_COUNT_DISPLAY
    return f"{value}%"


def numeric_or_null(value: float | None) -> float | None:
    if value is None:
        return None
    return value


def is_clock_untrusted(device: dict | None) -> bool:
    if not device:
        return False
    if device.get("clock_unreliable") is True:
        return True
    if device.get("clock_trusted") is False:
        return True
    return any(
        event.get("clock_unreliable") is True for event in (device.get("risks") or [])
    )


def align_history_points(days: list[str], history: list[dict]) -> list[dict]:
    by_date = {item["date"]: item for item in history}
    points = []
    for day in days:
        item = by_date.get(day)
        points.append(
            {
                "date": day,
                "status": (item or {}).get("status", "no_data"),
                "cpu": numeric_or_null((item or {}).get("cpu_percent")),
                "mem": numeric_or_null((item or {}).get("memory_percent")),
                "clock_untrusted": is_clock_untrusted(item),
            }
        )
    return points


def _frontend_text() -> str:
    chunks: list[str] = []
    for path in _FRONTEND.rglob("*"):
        if path.suffix in {".ts", ".tsx"}:
            chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


def _device_frontend_text() -> str:
    chunks: list[str] = []
    for path in [
        _FRONTEND / "pages" / "DeviceDetail.tsx",
        *(_FRONTEND / "device").glob("*.ts"),
        *(_FRONTEND / "components").glob("Device*.tsx"),
    ]:
        chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


class TestDevicePageContract(unittest.TestCase):
    def test_fetches_only_device_endpoints(self) -> None:
        page = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        self.assertIn("/api/device/", page)
        self.assertIn("/history", page)
        self.assertIn(f'HISTORY_DAYS = "{HISTORY_DAYS}"', page)
        self.assertNotIn("/api/overview", page)
        self.assertNotIn("/api/day", page)
        self.assertNotIn('"/api/history"', page)
        self.assertNotIn("待 P5T7", page)
        frontend_text = _frontend_text()
        self.assertNotIn("analysis.json", frontend_text)
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/data/", frontend_text))
        self.assertIsNone(re.search(r"fetch\(\s*[\"']/raw/", frontend_text))

    def test_day_inspection_no_longer_placeholder(self) -> None:
        day = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(encoding="utf-8")
        device = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        self.assertNotIn("待 P5T8", day)
        self.assertNotIn("待 P5T7", device)
        self.assertIn("/api/day", day)
        self.assertIn("/api/device/", device)

    def test_unknown_device_copy(self) -> None:
        page = (_FRONTEND / "pages" / "DeviceDetail.tsx").read_text(encoding="utf-8")
        fmt = (_FRONTEND / "device" / "format.ts").read_text(encoding="utf-8")
        self.assertIn(f'UNKNOWN_DEVICE_COPY = "{UNKNOWN_DEVICE_COPY}"', fmt)
        self.assertIn("UNKNOWN_DEVICE_COPY", page)
        self.assertIn("NO_DEVICE_ID_COPY", page)
        self.assertIn('err.code === "unknown_device"', page)

    def test_null_metrics_not_zero(self) -> None:
        fmt = (_FRONTEND / "device" / "format.ts").read_text(encoding="utf-8")
        hist = (_FRONTEND / "device" / "history.ts").read_text(encoding="utf-8")
        chart = (_FRONTEND / "components" / "DeviceTrendChart.tsx").read_text(
            encoding="utf-8"
        )
        resources = (_FRONTEND / "components" / "DeviceResources.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("value === null || value === undefined", fmt)
        self.assertIn("numericOrNull", hist)
        self.assertIn("connectNulls: false", chart)
        self.assertIn("formatNullablePercent(device.cpu_percent)", resources)
        self.assertIn("formatNullablePercent(device.memory_percent)", resources)
        self.assertNotIn("?? 0", fmt)
        self.assertNotIn("?? 0", hist)
        self.assertEqual(format_nullable_percent(None), "—")
        self.assertNotEqual(format_nullable_percent(None), "0")
        self.assertEqual(format_nullable_percent(0), "0%")
        self.assertIsNone(numeric_or_null(None))
        self.assertEqual(numeric_or_null(0), 0)
        self.assertIn('device.status === "no_data" || device.status === "not_run"', fmt)
        self.assertIn("unresolvedDaysLabel", fmt)

    def test_clock_uses_collection_date_not_device_time(self) -> None:
        device_text = _device_frontend_text()
        clock = (_FRONTEND / "device" / "clock.ts").read_text(encoding="utf-8")
        hist = (_FRONTEND / "device" / "history.ts").read_text(encoding="utf-8")
        chart = (_FRONTEND / "components" / "DeviceTrendChart.tsx").read_text(
            encoding="utf-8"
        )
        signals = (_FRONTEND / "components" / "DeviceSignals.tsx").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("device_recorded_time", hist)
        self.assertNotIn("device_recorded_time", chart)
        self.assertIn("deviceRecordedTimeLabel", signals)
        self.assertIn("clock_unreliable === true", clock)
        self.assertIn("item.date", hist)
        self.assertIn("point.date", chart)
        self.assertIn(CLOCK_UNTRUSTED_COPY, device_text)
        untrusted = {
            "date": "2026-09-15",
            "clock_unreliable": True,
            "risks": [{"clock_unreliable": True}],
        }
        self.assertTrue(is_clock_untrusted(untrusted))
        self.assertFalse(is_clock_untrusted({"date": "2026-09-15", "risks": []}))
        self.assertTrue(is_clock_untrusted({"clock_trusted": False}))

    def test_history_gaps_are_null_not_zero(self) -> None:
        days = ["2026-09-13", "2026-09-14", "2026-09-15"]
        history = [
            {"date": "2026-09-13", "status": "no_data"},
            {
                "date": "2026-09-15",
                "status": "healthy",
                "cpu_percent": 0,
                "memory_percent": 12.5,
            },
        ]
        points = align_history_points(days, history)
        self.assertEqual([p["date"] for p in points], days)
        self.assertIsNone(points[0]["cpu"])
        self.assertIsNone(points[1]["cpu"])
        self.assertEqual(points[2]["cpu"], 0)
        self.assertEqual(points[2]["mem"], 12.5)
        self.assertNotEqual(points[0]["cpu"], 0)
        self.assertEqual(points[0]["status"], "no_data")
        self.assertEqual(points[1]["status"], "no_data")


class TestDeviceApiContractUnchanged(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")

    def test_unknown_device_is_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            response = dispatch(root, "GET", "/api/device/no-such?date=2026-09-15")
            self.assertEqual(response.status, 404)
            body = _json_of(response)
            self.assertEqual(body["error"], "unknown_device")
            self.assertNotEqual(body.get("status"), "healthy")

    def test_device_null_cpu_not_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            device = assemble_device(root, date(2026, 9, 15), "dev-missing")
            assert device is not None
            payload = device.to_dict()
            self.assertEqual(payload["status"], "not_run")
            self.assertIsNone(payload.get("cpu_percent"))
            self.assertNotEqual(payload.get("cpu_percent"), 0)
            self.assertEqual(format_nullable_percent(payload.get("cpu_percent")), "—")
            ok = assemble_device(root, date(2026, 9, 15), "dev-ok")
            assert ok is not None
            self.assertEqual(ok.cpu_percent, 12.0)
            self.assertIsNone(ok.memory_percent)
            self.assertEqual(format_nullable_percent(ok.memory_percent), "—")

    def test_history_uses_collection_dates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            payload = assemble_device_history(root, "dev-ok", date(2026, 1, 1), 14)
            assert payload is not None
            self.assertEqual(len(payload["days"]), 14)
            points = align_history_points(payload["days"], payload["history"])
            self.assertEqual([p["date"] for p in points], payload["days"])
            self.assertTrue(all(p["status"] == "no_data" for p in points))
            self.assertTrue(all(p["cpu"] is None for p in points))
            self.assertNotIn(0, [p["cpu"] for p in points])

    def test_clock_unreliable_from_existing_risk_field(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            device = assemble_device(root, date(2026, 9, 15), "dev-p0")
            assert device is not None
            payload = device.to_dict()
            self.assertTrue(is_clock_untrusted(payload))
            self.assertTrue(payload.get("clock_unreliable"))
            self.assertNotIn("device_recorded_time", payload)
            ok = assemble_device(root, date(2026, 9, 15), "dev-ok")
            assert ok is not None
            self.assertFalse(is_clock_untrusted(ok.to_dict()))


if __name__ == "__main__":
    unittest.main()
