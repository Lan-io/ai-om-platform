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
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(_TESTS) not in sys.path:
    sys.path.insert(0, str(_TESTS))

from aion.cockpit.api import dispatch  # noqa: E402
from aion.cockpit.index import SCHEMA_VERSION, rebuild_index  # noqa: E402
from aion.cockpit.models import DeviceDay  # noqa: E402
from aion.cockpit.read_model import assemble_day  # noqa: E402

from test_cockpit_api import _inventory, _json_of, _normal_day, _write_json  # noqa: E402


def assemble_device(root: Path, day: date, device_id: str) -> DeviceDay | None:
    return next((d for d in assemble_day(root, day).devices if d.device_id == device_id), None)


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
            "healthy_devices": 2,
            "healthy_rate": 100,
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


class TestQualityReadModel(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "3")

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
            ok = assemble_device(root, date(2026, 9, 16), "dev-ok")
            assert ok is not None
            ok_payload = ok.to_dict()
            self.assertIs(ok_payload["clock_unreliable"], False)
            self.assertEqual(ok_payload["ntp_status"], "synchronized")
            self.assertEqual(
                ok_payload["device_recorded_time"], "2026-09-16 08:01:00+08:00"
            )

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
            overview = _json_of(dispatch(root, "GET", "/api/fleet?date=2026-01-01"))["day"]
            self.assertEqual(overview["day_status"], "no_data")
            self.assertIsNone(overview["counts"]["attempted"])
            self.assertIsNone(overview["counts"]["inspected"])
            self.assertIsNone(overview["counts"]["failed"])
            self.assertNotEqual(overview["counts"]["inspected"], 0)
            device = dispatch(root, "GET", "/api/device/dev-ok?date=2026-01-01")
            self.assertEqual(device.status, 200)
            payload = _json_of(device)["day_item"]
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
            )["day_item"]
            self.assertIs(device["clock_unreliable"], True)
            self.assertEqual(device.get("basic_status"), "ok")
            self.assertEqual(device.get("standard_status"), "ok")
            self.assertNotIn("deduction", json.dumps(device))
            day_body = assemble_day(root, date(2026, 9, 16)).to_dict()
            by_id = {row["device_id"]: row for row in day_body["devices"]}
            fleet = _json_of(dispatch(root, "GET", "/api/fleet?date=2026-09-16"))
            cards = {row["device_id"]: row for row in fleet["devices"]}
            self.assertIs(cards["dev-p0"]["clock_unreliable"], True)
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
            payload = _json_of(response)["day_item"]
            self.assertNotIn("clock_unreliable", payload)
            self.assertNotIn("ntp_status", payload)
            self.assertEqual(payload["parse_warnings"], [])
            self.assertFalse(payload["parse_warning"])


if __name__ == "__main__":
    unittest.main()
