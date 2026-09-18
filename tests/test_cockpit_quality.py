"""LAN-71 cockpit data-quality contract: NTP / parse / inspected. No SSH, no --all."""

from __future__ import annotations

import json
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
from aion.cockpit.read_model import assemble_day, assemble_device  # noqa: E402

from test_cockpit_api import _inventory, _json_of, _normal_day, _write_json  # noqa: E402
from test_cockpit_device import is_clock_untrusted  # noqa: E402


def _quality_day(root: Path, day: str = "2026-09-16") -> None:
    rows = _inventory()
    _write_json(root / "docs" / "device-inventory.json", rows)
    _write_json(
        root / "data" / day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 4,
            "attempted_count": 4,
            "succeeded_count": 3,
            "failed_count": 1,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-fail", "status": "fail"},
                {"device_id": "dev-parse", "status": "ok"},
                {"device_id": "dev-p0", "status": "ok"},
            ],
        },
    )
    _write_json(
        root / "data" / day / "summary_standard.json",
        {
            "profile": "standard",
            "eligible_count": 3,
            "attempted_count": 3,
            "succeeded_count": 3,
            "failed_count": 0,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-parse", "status": "ok"},
                {"device_id": "dev-p0", "status": "ok"},
            ],
        },
    )
    _write_json(
        root / "reports" / day / "analysis.json",
        {
            "date": day,
            "health_score": 80,
            "risk_level": "LOW",
            "inspected_count": 2,
            "inspected": [
                {
                    "device_id": "dev-ok",
                    "hostname": "OK-SW",
                    "basic_status": "ok",
                    "standard_status": "ok",
                    "clock_unreliable": False,
                    "ntp_status": "synchronized",
                },
                {
                    "device_id": "dev-p0",
                    "hostname": "CORE-SW",
                    "basic_status": "ok",
                    "standard_status": "ok",
                    "clock_unreliable": True,
                    "clock_note": "时钟不可靠（NTP 未对齐，不采信设备时间）",
                    "ntp_synchronized": False,
                },
            ],
            "risks": [
                {
                    "device_id": "dev-p0",
                    "severity": "P3",
                    "code": "ntp_unsync",
                    "problem": "NTP 未同步",
                    "clock_unreliable": True,
                },
                {
                    "device_id": "dev-ok",
                    "severity": "P3",
                    "code": "cpu_high",
                    "problem": "CPU 偏高",
                    "clock_unreliable": False,
                    "device_recorded_time": "2026-09-16 08:01:00+08:00",
                },
            ],
            "parse_warnings": [
                {
                    "device_id": "dev-parse",
                    "code": "json_broken",
                    "file": "alarms.json",
                    "message": "alarms.json 损坏",
                },
                {
                    "device_id": "dev-parse",
                    "code": "log_timestamps_unparsed",
                    "message": "时间戳解析失败",
                },
            ],
        },
    )


def _frontend_quality_text() -> str:
    chunks: list[str] = []
    for path in [
        _FRONTEND / "pages" / "DeviceDetail.tsx",
        _FRONTEND / "pages" / "DayInspection.tsx",
        _FRONTEND / "components" / "DeviceDayStatus.tsx",
        _FRONTEND / "components" / "DeviceSignals.tsx",
        _FRONTEND / "components" / "TodayOverview.tsx",
        _FRONTEND / "device" / "format.ts",
        _FRONTEND / "device" / "clock.ts",
        _FRONTEND / "device" / "history.ts",
        _FRONTEND / "components" / "DeviceTrendChart.tsx",
    ]:
        chunks.append(path.read_text(encoding="utf-8"))
    return "\n".join(chunks)


class TestQualityReadModel(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "1")

    def test_clock_unreliable_on_device_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root)
            rebuild_index(root, day=date(2026, 9, 16))
            bad = assemble_device(root, date(2026, 9, 16), "dev-p0")
            assert bad is not None
            payload = bad.to_dict()
            self.assertIs(payload["clock_unreliable"], True)
            self.assertEqual(
                payload["clock_note"],
                "时钟不可靠（NTP 未对齐，不采信设备时间）",
            )
            self.assertIs(payload["ntp_synchronized"], False)
            self.assertNotIn("device_recorded_time", payload)
            self.assertTrue(is_clock_untrusted(payload))
            ok = assemble_device(root, date(2026, 9, 16), "dev-ok")
            assert ok is not None
            ok_payload = ok.to_dict()
            self.assertIs(ok_payload["clock_unreliable"], False)
            self.assertEqual(ok_payload["ntp_status"], "synchronized")
            self.assertEqual(
                ok_payload["device_recorded_time"], "2026-09-16 08:01:00+08:00"
            )
            self.assertFalse(is_clock_untrusted(ok_payload))

    def test_parse_warnings_count_and_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root)
            rebuild_index(root, day=date(2026, 9, 16))
            parse_dev = assemble_device(root, date(2026, 9, 16), "dev-parse")
            assert parse_dev is not None
            payload = parse_dev.to_dict()
            self.assertTrue(payload["parse_warning"])
            self.assertEqual(len(payload["parse_warnings"]), 2)
            self.assertEqual(payload["parse_warnings"][0]["file"], "alarms.json")
            ok = assemble_device(root, date(2026, 9, 16), "dev-ok")
            assert ok is not None
            ok_payload = ok.to_dict()
            self.assertFalse(ok_payload["parse_warning"])
            self.assertEqual(ok_payload["parse_warnings"], [])

    def test_inspected_less_than_attempted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root)
            rebuild_index(root, day=date(2026, 9, 16))
            summary = assemble_day(root, date(2026, 9, 16))
            body = summary.to_dict()
            self.assertEqual(body["counts"]["attempted"], 4)
            self.assertEqual(body["counts"]["inspected"], 2)
            self.assertNotEqual(body["counts"]["attempted"], body["counts"]["inspected"])
            self.assertEqual(body["counts"]["failed"], 1)
            self.assertGreater(body["counts"]["not_run"], 0)

    def test_missing_day_counts_null_and_no_500(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            overview = _json_of(dispatch(root, "GET", "/api/overview?date=2026-01-01"))
            self.assertEqual(overview["day_status"], "no_data")
            self.assertIsNone(overview["counts"]["attempted"])
            self.assertIsNone(overview["counts"]["inspected"])
            self.assertIsNone(overview["counts"]["failed"])
            self.assertNotEqual(overview["counts"]["inspected"], 0)
            device = dispatch(root, "GET", "/api/device/dev-ok?date=2026-01-01")
            self.assertEqual(device.status, 200)
            payload = _json_of(device)
            self.assertEqual(payload["status"], "no_data")
            self.assertNotIn("clock_unreliable", payload)
            self.assertEqual(payload.get("parse_warnings"), [])
            self.assertFalse(payload["parse_warning"])

    def test_api_device_and_day_expose_quality_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _quality_day(root)
            rebuild_index(root, day=date(2026, 9, 16))
            device = _json_of(
                dispatch(root, "GET", "/api/device/dev-p0?date=2026-09-16")
            )
            self.assertIs(device["clock_unreliable"], True)
            self.assertEqual(device.get("basic_status"), "ok")
            self.assertEqual(device.get("standard_status"), "ok")
            self.assertNotIn("deduction", json.dumps(device))
            day_body = _json_of(dispatch(root, "GET", "/api/day?date=2026-09-16"))
            by_id = {row["device_id"]: row for row in day_body["devices"]}
            self.assertIs(by_id["dev-p0"]["clock_unreliable"], True)
            self.assertIs(by_id["dev-ok"]["clock_unreliable"], False)
            self.assertEqual(len(by_id["dev-parse"]["parse_warnings"]), 2)
            self.assertEqual(day_body["counts"]["attempted"], 4)
            self.assertEqual(day_body["counts"]["inspected"], 2)

    def test_missing_ntp_fields_do_not_500(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            response = dispatch(root, "GET", "/api/device/dev-ok?date=2026-09-15")
            self.assertEqual(response.status, 200)
            payload = _json_of(response)
            self.assertNotIn("clock_unreliable", payload)
            self.assertNotIn("ntp_status", payload)
            self.assertEqual(payload["parse_warnings"], [])
            self.assertFalse(payload["parse_warning"])


class TestQualityFrontend(unittest.TestCase):
    def test_device_page_consumes_quality_fields(self) -> None:
        status = (_FRONTEND / "components" / "DeviceDayStatus.tsx").read_text(
            encoding="utf-8"
        )
        signals = (_FRONTEND / "components" / "DeviceSignals.tsx").read_text(
            encoding="utf-8"
        )
        clock = (_FRONTEND / "device" / "clock.ts").read_text(encoding="utf-8")
        hist = (_FRONTEND / "device" / "history.ts").read_text(encoding="utf-8")
        chart = (_FRONTEND / "components" / "DeviceTrendChart.tsx").read_text(
            encoding="utf-8"
        )
        overview = (_FRONTEND / "components" / "TodayOverview.tsx").read_text(
            encoding="utf-8"
        )
        day_page = (_FRONTEND / "pages" / "DayInspection.tsx").read_text(
            encoding="utf-8"
        )
        self.assertIn("parseWarningCount", status)
        self.assertIn("parseWarningSummary", status)
        self.assertIn("basic_status", status)
        self.assertIn("standard_status", status)
        self.assertIn("clockLabel", signals)
        self.assertIn("CLOCK_UNTRUSTED_COPY", signals)
        self.assertIn("clock_unreliable === true", clock)
        self.assertIn("Never use a device-reported clock", hist)
        self.assertNotIn("device_recorded_time", chart)
        self.assertIn("counts.inspected", overview)
        self.assertIn("已巡检", overview)
        self.assertIn("已巡检", day_page)
        text = _frontend_quality_text()
        self.assertNotIn("analysis.json", text)


def device_recorded_time_label(device: dict) -> str:
    if device.get("clock_unreliable") is True:
        return "—"
    value = device.get("device_recorded_time")
    if value is None or value == "":
        return "—"
    return str(value)


class TestQualityDisplayHelpers(unittest.TestCase):
    def test_untrusted_time_is_dash(self) -> None:
        self.assertEqual(
            device_recorded_time_label(
                {
                    "clock_unreliable": True,
                    "device_recorded_time": "2026-09-16 08:01:00+08:00",
                }
            ),
            "—",
        )
        self.assertEqual(
            device_recorded_time_label(
                {
                    "clock_unreliable": False,
                    "device_recorded_time": "2026-09-16 08:01:00+08:00",
                }
            ),
            "2026-09-16 08:01:00+08:00",
        )


if __name__ == "__main__":
    unittest.main()
