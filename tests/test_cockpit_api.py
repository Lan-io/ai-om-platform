"""LAN-48 cockpit read-model / API: temp-dir fixtures, no SSH, no --all collect."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.api import BIND_HOST, dispatch, serve  # noqa: E402
from aion.cockpit.cli import main as rebuild_main  # noqa: E402
from aion.cockpit.index import SCHEMA_VERSION, rebuild_index  # noqa: E402
from aion.cockpit.read_model import assemble_day, assemble_overview  # noqa: E402
from aion.cockpit.serve import main as serve_main  # noqa: E402
from aion.paths import cockpit_index_file  # noqa: E402


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_text(path: Path, text: str = "x\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _inventory() -> list[dict[str, object]]:
    rows = []
    for device_id, hostname, role in (
        ("dev-ok", "OK-SW", "access"),
        ("dev-fail", "FAIL-SW", "access"),
        ("dev-p3", "P3-SW", "access"),
        ("dev-parse", "PARSE-SW", "access"),
        ("dev-p0", "CORE-SW", "core"),
        ("dev-missing", "SKIP-SW", "access"),
    ):
        rows.append(
            {
                "id": device_id,
                "hostname": hostname,
                "management_ip": f"10.0.0.{len(rows) + 1}",
                "vendor": "Huawei",
                "role": role,
                "site": "JYFWZX",
                "enabled": True,
                "username": "nmclaw",
                "ssh_key": "nmclaw_rsa",
                "ssh_port": 22,
            }
        )
    return rows


def _normal_day(root: Path, day: str = "2026-09-15") -> None:
    _write_json(root / "docs" / "device-inventory.json", _inventory())
    _write_json(
        root / "data" / day / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 5,
            "attempted_count": 5,
            "succeeded_count": 4,
            "failed_count": 1,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-fail", "status": "fail"},
                {"device_id": "dev-p3", "status": "ok"},
                {"device_id": "dev-parse", "status": "ok"},
                {"device_id": "dev-p0", "status": "ok"},
            ],
        },
    )
    _write_json(
        root / "data" / day / "summary_standard.json",
        {
            "profile": "standard",
            "eligible_count": 5,
            "attempted_count": 4,
            "succeeded_count": 4,
            "failed_count": 0,
            "devices": [
                {"device_id": "dev-ok", "status": "ok"},
                {"device_id": "dev-fail", "status": "skipped"},
                {"device_id": "dev-p3", "status": "ok"},
                {"device_id": "dev-parse", "status": "ok"},
                {"device_id": "dev-p0", "status": "ok"},
            ],
        },
    )
    _write_json(
        root / "reports" / day / "analysis.json",
        {
            "date": day,
            "health_score": 70,
            "risk_level": "CRITICAL",
            "inspected_count": 5,
            "inspected": [
                {
                    "device_id": "dev-ok",
                    "hostname": "OK-SW",
                    "worst_severity": None,
                    "basic_status": "ok",
                    "standard_status": "ok",
                    "backup_status": "unchanged",
                    "backup_status_label": "与上次相同",
                    "cpu_percent": 12.0,
                },
                {
                    "device_id": "dev-fail",
                    "hostname": "FAIL-SW",
                    "worst_severity": "P1",
                    "basic_status": "fail",
                    "standard_status": "skipped",
                },
                {
                    "device_id": "dev-p3",
                    "hostname": "P3-SW",
                    "worst_severity": "P3",
                    "basic_status": "ok",
                    "cpu_percent": 81.0,
                },
                {
                    "device_id": "dev-parse",
                    "hostname": "PARSE-SW",
                    "worst_severity": None,
                    "basic_status": "ok",
                },
                {
                    "device_id": "dev-p0",
                    "hostname": "CORE-SW",
                    "worst_severity": "P0",
                    "basic_status": "ok",
                },
            ],
            "risks": [
                {
                    "device_id": "dev-fail",
                    "severity": "P1",
                    "code": "collect_fail",
                    "problem": "采集失败",
                },
                {
                    "device_id": "dev-p3",
                    "severity": "P3",
                    "code": "cpu_high",
                    "problem": "CPU 偏高",
                    "status": "new",
                    "status_label": "新增",
                    "consecutive_days": 1,
                },
                {
                    "device_id": "dev-p0",
                    "severity": "P0",
                    "code": "chassis_fail",
                    "problem": "机框故障",
                    "clock_unreliable": True,
                },
            ],
            "parse_warnings": [
                {
                    "device_id": "dev-parse",
                    "code": "log_timestamps_unparsed",
                    "message": "时间戳解析失败",
                },
                {
                    "device_id": "dev-p0",
                    "code": "json_broken",
                    "message": "alarms.json 损坏",
                },
            ],
        },
    )
    _write_text(root / "reports" / day / "daily_inspection.html", "<html>ok</html>\n")
    _write_text(root / "reports" / day / "registration.xlsx", "xlsx-bytes")
    _write_text(
        root / "raw" / day / "dev-ok" / "display_version.txt",
        "SECRET-RAW-BODY",
    )
    _write_text(root / "backups" / day / "dev-ok.cfg", "SECRET-CFG\n")


def _json_of(response: Any) -> dict:
    payload = json.loads(response.body.decode("utf-8"))
    assert isinstance(payload, dict)
    return payload


def _by_id(devices: list[dict]) -> dict[str, dict]:
    return {row["device_id"]: row for row in devices}


class TestCockpitReadModel(unittest.TestCase):
    def test_schema_version_unchanged(self) -> None:
        self.assertEqual(SCHEMA_VERSION, "2")

    def test_normal_day_status_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            summary = assemble_day(root, date(2026, 9, 15))
            devices = {item.device_id: item for item in summary.devices}
            self.assertEqual(devices["dev-ok"].status, "healthy")
            self.assertFalse(devices["dev-ok"].parse_warning)
            self.assertEqual(devices["dev-ok"].backup_status, "unchanged")
            self.assertEqual(devices["dev-fail"].status, "collect_failed")
            self.assertEqual(devices["dev-p3"].status, "info")
            self.assertEqual(devices["dev-parse"].status, "parse_warning")
            self.assertTrue(devices["dev-parse"].parse_warning)
            self.assertEqual(devices["dev-p0"].status, "critical")
            self.assertTrue(devices["dev-p0"].parse_warning)
            self.assertEqual(devices["dev-missing"].status, "not_run")
            self.assertEqual(summary.high_risk, 2)
            self.assertEqual(summary.info, 1)
            self.assertEqual(summary.risk_total, 3)

    def test_risk_counts_null_without_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            _write_json(
                root / "data" / "2026-09-01" / "summary_basic.json",
                {
                    "eligible_count": 1,
                    "attempted_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "devices": [{"device_id": "dev-ok", "status": "ok"}],
                },
            )
            rebuild_index(root, day=date(2026, 9, 1))
            overview = assemble_overview(root, date(2026, 9, 1))
            self.assertIsNone(overview["counts"]["high_risk"])
            self.assertIsNone(overview["counts"]["info"])
            self.assertIsNone(overview["counts"]["risk_total"])
            self.assertNotEqual(overview["counts"]["high_risk"], 0)
            self.assertEqual(overview["counts"]["failed"], 0)
            devices = _by_id(
                assemble_day(root, date(2026, 9, 1)).to_dict()["devices"]
            )
            self.assertEqual(devices["dev-ok"]["status"], "healthy")
            self.assertEqual(devices["dev-missing"]["status"], "not_run")

    def test_missing_day_is_no_data_not_zero_risk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            rebuild_index(root, day=date(2026, 1, 1))
            overview = assemble_overview(root, date(2026, 1, 1))
            self.assertEqual(overview["day_status"], "no_data")
            self.assertIsNone(overview["counts"]["attempted"])
            self.assertIsNone(overview["counts"]["high_risk"])
            self.assertIsNone(overview["counts"]["failed"])
            self.assertNotEqual(overview["counts"]["high_risk"], 0)


class TestCockpitAPIDispatch(unittest.TestCase):
    def test_api_endpoints_and_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            self.assertEqual(rebuild_main(["--date", "2026-09-15", "--root", str(root)]), 0)
            overview = _json_of(
                dispatch(root, "GET", "/api/overview?date=2026-09-15")
            )
            self.assertEqual(overview["date"], "2026-09-15")
            self.assertIn("attention", overview)
            self.assertEqual(overview["counts"]["high_risk"], 2)
            self.assertEqual(overview["counts"]["info"], 1)
            self.assertEqual(overview["counts"]["risk_total"], 3)
            self.assertTrue(overview["exports"]["daily_inspection_html"])
            day_body = _json_of(dispatch(root, "GET", "/api/day?date=2026-09-15"))
            devices = _by_id(day_body["devices"])
            self.assertEqual(devices["dev-fail"]["status"], "collect_failed")
            self.assertNotIn("analysis.json", json.dumps(day_body))
            device = _json_of(
                dispatch(root, "GET", "/api/device/dev-p3?date=2026-09-15")
            )
            self.assertEqual(device["status"], "info")
            self.assertEqual(device["risks"][0]["trend_status"], "new")
            self.assertNotIn("deduction", device["risks"][0])
            history = _json_of(
                dispatch(
                    root,
                    "GET",
                    "/api/device/dev-ok/history?date=2026-09-15&days=3",
                )
            )
            self.assertEqual(len(history["history"]), 3)
            self.assertEqual(history["history"][-1]["status"], "healthy")
            self.assertEqual(history["history"][0]["status"], "no_data")
            matrix = _json_of(
                dispatch(root, "GET", "/api/history?date=2026-09-15&days=2")
            )
            self.assertEqual(matrix["days"], ["2026-09-14", "2026-09-15"])
            html = dispatch(
                root, "GET", "/export/daily_inspection.html?date=2026-09-15"
            )
            self.assertEqual(html.status, 200)
            self.assertIn(b"<html>ok</html>", html.body)
            xlsx = dispatch(
                root, "GET", "/export/registration.xlsx?date=2026-09-15"
            )
            self.assertEqual(xlsx.status, 200)
            self.assertEqual(xlsx.body, b"xlsx-bytes")

    def test_missing_day_and_empty_index_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            response = dispatch(root, "GET", "/api/overview?date=2026-02-02")
            self.assertEqual(response.status, 200)
            body = _json_of(response)
            self.assertEqual(body["day_status"], "no_data")
            self.assertIsNone(body["counts"]["high_risk"])
            self.assertFalse(cockpit_index_file(root).exists())

    def test_export_only_html_xlsx_raw_backups_404(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            cases = (
                "/raw/2026-09-15/dev-ok/display_version.txt",
                "/backups/2026-09-15/dev-ok.cfg",
                "/export/../../../raw/2026-09-15/dev-ok/display_version.txt",
                "/export/daily_inspection.md?date=2026-09-15",
                "/export/dev-ok.cfg?date=2026-09-15",
                "/api/device/../secrets?date=2026-09-15",
            )
            for path in cases:
                response = dispatch(root, "GET", path)
                self.assertEqual(response.status, 404, msg=path)
                self.assertNotIn(b"SECRET-RAW-BODY", response.body)
                self.assertNotIn(b"SECRET-CFG", response.body)
            missing = dispatch(
                root, "GET", "/export/daily_inspection.html?date=2026-01-01"
            )
            self.assertEqual(missing.status, 404)
            self.assertEqual(_json_of(missing)["error"], "export_missing")

    def test_invalid_date_is_400(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            response = dispatch(Path(tmp), "GET", "/api/day?date=2026/09/15")
            self.assertEqual(response.status, 400)
            self.assertEqual(_json_of(response)["error"], "invalid_date")

    def test_host_flag_rejected(self) -> None:
        code = serve_main(["--host", "0.0.0.0"])
        self.assertEqual(code, 2)
        with self.assertRaises(ValueError):
            with tempfile.TemporaryDirectory() as tmp:
                serve(Path(tmp), host="0.0.0.0", port=0)

    def test_bind_loopback_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _normal_day(root)
            rebuild_index(root, day=date(2026, 9, 15))
            httpd = serve(root, port=0)
            try:
                host, port = httpd.server_address[:2]
                self.assertEqual(host, BIND_HOST)
                self.assertNotEqual(host, "0.0.0.0")
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/overview?date=2026-09-15",
                    timeout=5,
                ) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(payload["date"], "2026-09-15")
                    self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(
                        f"http://127.0.0.1:{port}/raw/2026-09-15/dev-ok/display_version.txt",
                        timeout=5,
                    )
                self.assertEqual(ctx.exception.code, 404)
            finally:
                httpd.shutdown()
                httpd.server_close()

    def test_malformed_analysis_api_not_healthy(self) -> None:
        """When analysis.json is malformed, overview and /api/day must never report healthy."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            day_str = "2026-09-15"
            day = date(2026, 9, 15)
            _write_json(root / "docs" / "device-inventory.json", _inventory())
            _write_json(
                root / "data" / day_str / "summary_basic.json",
                {
                    "eligible_count": 1,
                    "attempted_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "devices": [{"device_id": "dev-ok", "status": "ok"}],
                },
            )
            _write_json(
                root / "data" / day_str / "summary_standard.json",
                {
                    "eligible_count": 1,
                    "attempted_count": 1,
                    "succeeded_count": 1,
                    "failed_count": 0,
                    "devices": [{"device_id": "dev-ok", "status": "ok"}],
                },
            )
            # Malformed analysis.json
            _write_json(
                root / "reports" / day_str / "analysis.json",
                {"inspected": [{"device_id": "dev-ok"}], "risks": 123},
            )
            rebuild_index(root, day=day)

            # Test /api/overview
            resp_overview = dispatch(root, "GET", f"/api/overview?date={day_str}")
            self.assertEqual(resp_overview.status, 200)
            data_overview = _json_of(resp_overview)
            self.assertFalse(data_overview["has_analysis"])
            self.assertIsNone(data_overview["counts"]["high_risk"])
            self.assertIsNone(data_overview["counts"]["info"])
            self.assertIsNone(data_overview["counts"]["risk_total"])
            self.assertNotEqual(data_overview["day_status"], "healthy")
            self.assertEqual(data_overview["day_status"], "not_run")

            # Test /api/day
            resp_day = dispatch(root, "GET", f"/api/day?date={day_str}")
            self.assertEqual(resp_day.status, 200)
            data_day = _json_of(resp_day)
            self.assertFalse(data_day["has_analysis"])
            self.assertIsNone(data_day["counts"]["high_risk"])
            self.assertIsNone(data_day["counts"]["info"])
            self.assertIsNone(data_day["counts"]["risk_total"])
            self.assertNotEqual(data_day["day_status"], "healthy")
            self.assertEqual(data_day["day_status"], "not_run")
            dev_map = {d["device_id"]: d for d in data_day["devices"]}
            self.assertIn("dev-ok", dev_map)
            self.assertNotEqual(dev_map["dev-ok"]["status"], "healthy")
            self.assertEqual(dev_map["dev-ok"]["status"], "not_run")


if __name__ == "__main__":
    unittest.main()
