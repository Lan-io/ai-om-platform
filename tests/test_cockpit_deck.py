"""LAN-155 cockpit read model / API: temp-dir fixtures, no SSH, no collect."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cockpit.api import dispatch  # noqa: E402
from aion.cockpit.deck import (  # noqa: E402
    assemble_device_dossier,
    assemble_device_trend,
    assemble_fleet,
    assemble_timeline,
    list_available_days,
    uptime_minutes,
)

DAY = "2026-10-30"
PREV = "2026-10-29"
TODAY = date(2026, 10, 30)


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _inventory() -> list[dict[str, Any]]:
    return [
        {
            "id": "dev-01",
            "hostname": "CORE-SW",
            "management_ip": "10.0.0.1",
            "vendor": "H3C",
            "model": "S10506",
            "device_type": "switch",
            "role": "core",
            "site": "JYFWZX",
            "enabled": True,
            "tags": ["core", "critical"],
            "username": "nmclaw",
            "auth_method": "publickey",
            "ssh_key": "secret_rsa",
            "ssh_port": 22,
        },
        {
            "id": "dev-02",
            "hostname": "ACC-SW",
            "management_ip": "10.0.0.2",
            "vendor": "Huawei",
            "model": "S5720",
            "device_type": "switch",
            "role": "access",
            "site": "JYFWZX",
            "enabled": True,
            "username": "nmclaw",
            "ssh_key": "secret_rsa",
        },
    ]


def _meta(device_id: str, profile: str, start: str, end: str) -> dict[str, Any]:
    return {
        "device_id": device_id,
        "profile": profile,
        "collection_date": DAY,
        "started_at": f"{DAY} {start}",
        "finished_at": f"{DAY} {end}",
        "success": True,
        "error": None,
        "ssh_key": "secret_rsa",
        "raw_dir": f"C:\\private\\raw\\{DAY}\\{device_id}",
        "data_dir": f"C:\\private\\data\\{DAY}\\{device_id}",
        "commands": [
            {
                "name": "version",
                "command": "display version",
                "ok": True,
                "required": True,
                "raw_path": "C:\\private\\raw\\x.txt",
                "bytes": 1200,
                "nonblank": True,
                "error": None,
            },
            {
                "name": "irf",
                "command": "display irf",
                "ok": False,
                "required": False,
                "raw_path": "C:\\private\\raw\\y.txt",
                "bytes": 40,
                "nonblank": True,
                "error": "% Incomplete command",
            },
        ],
    }


def _device_day(root: Path, device_id: str, day: str = DAY, cpu: float = 8.0) -> None:
    base = root / "data" / day / device_id
    _write(base / "identity.json", {
        "hostname": device_id.upper(),
        "model": "H3C S10506",
        "software_version": "7.1.070",
        "uptime": "62 weeks, 6 days, 3 hours, 55 minutes",
        "serial_number": "SN-1",
        "serial_numbers": ["SN-1", "SN-2"],
    })
    _write(base / "clock.json", {
        "device_time": f"{day} 03:30:15+08:00",
        "timezone": "bj+08:00",
        "ntp_synchronized": True,
        "ntp_detail": "synchronized; stratum=3",
        "inputs": {"ntp": ["ntp"]},
    })
    _write(base / "resources.json", {
        "cpu": {"system_cpu_usage_percent": cpu, "details": [], "raw_summary": "max"},
        "memory": {
            "memory_using_percent": 57.6,
            "total": "100 KB",
            "used": "57 KB",
            "free": "43 KB",
            "slots": [{"total_kb": 100, "used_kb": 57, "free_kb": 43, "using_percent": 57.0}],
        },
    })
    _write(base / "stack.json", {
        "stack_type": "irf",
        "members": [{"chassis_id": 1, "role": "Master"}, {"chassis_id": 2, "role": "Standby"}],
        "raw_source": "irf",
    })
    _write(base / "environment.json", {
        "power": {"present": 1, "supplying": 1, "count": 2, "items": [
            {"id": "PWR0", "online": "Present", "state": "Normal"},
            {"id": "PWR1", "online": "Absent", "state": "Absent"},
        ]},
        "fans": {"present": 1, "count": 1, "items": [{"id": "FAN0", "online": "Present", "state": "Normal"}]},
        "temperature": {"count": 2, "abnormal": 0, "max_c": 47, "items": [
            {"slot": 0, "sensor": "hotspot 1", "status": "Normal", "current_c": 34, "upper_c": 80},
            {"slot": 1, "sensor": "hotspot 2", "status": "Normal", "current_c": 47, "upper_c": 50},
        ]},
        "inputs": {"power": ["power"], "fans": ["fan"], "temperature": ["environment"]},
    })
    _write(base / "interfaces.json", {
        "total": 4, "up": 2, "down": 1, "admin_down": 1, "other": 0,
        "error_in_sum": 0, "error_out_sum": 0,
        "interfaces_sample": [{"name": "GE1/0/1", "state": "up", "line": "GE1/0/1 UP UP -- uplink"}],
    })
    _write(base / "alarms.json", {
        "active_count": 1,
        "max_severity": "INFO",
        "active_sample": ["INFO Power 1 is absent."],
        "trap_count": 0,
        "log_count": 3,
        "recent_log_count": 3,
        "recent_log_last_24h_count": 3,
        "recent_log_sample": ["log a"],
        "recent_log_events": ["log a", "log b", "log c"],
        "time_filter": "parsed",
        "inputs": {"alarms": ["alarm"]},
    })
    _write(base / "config_backup.json", {
        "collected": True,
        "raw_path": "C:\\private\\raw\\cfg.txt",
        "bytes": 40646,
        "backup_path": "C:\\private\\backups\\x.cfg",
    })
    _write(base / "meta_basic.json", _meta(device_id, "basic", "02:30:02", "02:30:10"))
    _write(base / "meta_standard.json", _meta(device_id, "standard", "03:30:02", "03:30:17"))


def _summary(profile: str, start: str, end: str) -> dict[str, Any]:
    return {
        "profile": profile,
        "mode": "all",
        "collection_date": DAY,
        "started_at": f"{DAY} {start}",
        "finished_at": f"{DAY} {end}",
        "eligible_count": 2,
        "attempted_count": 2,
        "succeeded_count": 2,
        "failed_count": 0,
        "success": True,
        "devices": [
            {"device_id": "dev-01", "hostname": "CORE-SW", "status": "ok", "message": "OK"},
            {"device_id": "dev-02", "hostname": "ACC-SW", "status": "ok", "message": "OK"},
        ],
    }


def _analysis(day: str, *, legacy: bool = False) -> dict[str, Any]:
    """``legacy`` = pre-LAN-159 file: old summed score, no healthy_* / device_score."""
    fleet: dict[str, Any] = (
        {"health_score": 44} if legacy else {"healthy_devices": 1, "healthy_rate": 50}
    )
    return {
        "date": day,
        "generated_at": f"{day} 04:00:03",
        "inventory_total": 2,
        "inspected_count": 2,
        **fleet,
        "risk_level": "HIGH",
        "counts": {"risk_devices": 1, "alarm_devices": 1},
        "charts": {
            "severity": [{"key": "P1", "label": "P1", "value": 1}],
            "outcome": [{"key": "ok", "label": "正常", "value": 1}],
        },
        "profiles": {
            "basic": {"succeeded": 2, "failed": 0, "started_at": f"{day} 02:30:02", "finished_at": f"{day} 02:34:12"},
        },
        "inspected": [
            {"device_id": "dev-01", "hostname": "CORE-SW", "basic_status": "ok", "standard_status": "ok",
             "cpu_percent": 8.0, "memory_percent": 57.6, "backup_status": "changed",
             "backup_status_label": "有变更", "worst_severity": "P1"},
            {"device_id": "dev-02", "hostname": "ACC-SW", "basic_status": "ok", "standard_status": "ok"},
        ],
        "risks": [
            {"device_id": "dev-01", "hostname": "CORE-SW", "management_ip": "10.0.0.1",
             "severity": "P1", "code": "env_fan_fault", "problem": "风扇故障", "deduction": 8,
             "trend": "continuing", "consecutive_days": 3},
        ],
        "alarm_lines": [{"device_id": "dev-01", "severity": "P3", "code": "alarm_power_absent"}],
        "parse_warnings": [],
        "recommendations": ["CORE-SW（10.0.0.1）：现场检查风扇。"],
        "top_cpu": [{"device_id": "dev-01", "value": 8.0}],
        "top_memory": [{"device_id": "dev-01", "value": 57.6}],
        "trend": {
            "available": True,
            "previous_date": PREV,
            "new": [],
            "continuing": [{"device_id": "dev-01", "code": "env_fan_fault", "status": "continuing"}],
            "resolved": [],
            "counts": {"new": 0, "continuing": 1, "resolved": 0},
            "resources": [{"device_id": "dev-01", "cpu": 8.0, "cpu_previous": 7.0, "cpu_delta": 1.0}],
        },
    }


def _tree(root: Path) -> None:
    _write(root / "docs" / "device-inventory.json", _inventory())
    for device_id in ("dev-01", "dev-02"):
        _device_day(root, device_id)
    _device_day(root, "dev-01", day=PREV, cpu=7.0)
    _write(root / "data" / DAY / "summary_basic.json", _summary("basic", "02:30:02", "02:34:12"))
    _write(root / "data" / DAY / "summary_standard.json", _summary("standard", "03:30:02", "03:33:21"))
    _write(root / "reports" / DAY / "analysis.json", _analysis(DAY))
    _write(root / "reports" / DAY / "daily_inspection.html", "<html></html>")
    _write(root / "reports" / PREV / "analysis.json", _analysis(PREV, legacy=True))


class DeckTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _tree(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class TestUptime(unittest.TestCase):
    def test_vendor_formats(self) -> None:
        self.assertEqual(uptime_minutes("1 week, 1 day, 1 hour, 1 minute"), 7 * 1440 + 1440 + 61)
        self.assertEqual(uptime_minutes("62 week(s), 6 day(s),  3 hour(s)"), (62 * 7 + 6) * 1440 + 180)
        self.assertEqual(uptime_minutes("1611 days, 6 hours, 49 minutes"), 1611 * 1440 + 6 * 60 + 49)
        self.assertIsNone(uptime_minutes("unknown"))
        self.assertIsNone(uptime_minutes(None))


class TestDays(DeckTestCase):
    def test_lists_days_newest_first_with_flags(self) -> None:
        payload = list_available_days(self.root)
        self.assertEqual([d["date"] for d in payload["days"]], [DAY, PREV])
        today = payload["days"][0]
        self.assertEqual(today["device_count"], 2)
        self.assertTrue(today["has_analysis"])
        self.assertTrue(today["has_daily_inspection_html"])
        self.assertFalse(today["has_registration_xlsx"])
        self.assertEqual(payload["latest"], DAY)

    def test_empty_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                list_available_days(Path(tmp)),
                {"days": [], "latest": None, "dataset": {"mode": "local", "sanitized": False}},
            )


class TestFleet(DeckTestCase):
    def test_cards_consume_device_files(self) -> None:
        fleet = assemble_fleet(self.root, TODAY)
        self.assertEqual(len(fleet["devices"]), 2)
        card = fleet["devices"][0]
        self.assertEqual(card["device_id"], "dev-01")
        self.assertEqual(card["status"], "warning")
        self.assertEqual(card["risk_level"], "P1")
        self.assertEqual(card["risk_codes"], ["env_fan_fault"])
        self.assertEqual(card["tags"], ["core", "critical"])
        self.assertEqual(card["interfaces"]["up"], 2)
        self.assertEqual(card["power"]["states"], {"Normal": 1, "Absent": 1})
        self.assertEqual(card["temperature"]["max_c"], 47.0)
        # hotspot 2 is 47/50: closest to its own limit, not the highest reading.
        self.assertEqual(card["temperature"]["hottest"]["sensor"], "hotspot 2")
        self.assertEqual(card["alarms"]["log_24h"], 3)
        self.assertEqual(card["backup"]["status"], "changed")
        self.assertEqual(card["stack"], {"type": "irf", "members": 2})
        self.assertEqual(card["collect"]["standard"]["duration_s"], 15)
        self.assertEqual(card["collect"]["standard"]["commands_ok"], 1)
        self.assertEqual(card["collect"]["standard"]["commands_total"], 2)
        self.assertEqual(card["uptime_minutes"], uptime_minutes("62 weeks, 6 days, 3 hours, 55 minutes"))

    def test_analysis_and_runs(self) -> None:
        fleet = assemble_fleet(self.root, TODAY)
        self.assertEqual(fleet["analysis"]["healthy_devices"], 1)
        self.assertEqual(fleet["analysis"]["healthy_rate"], 50)
        self.assertNotIn("health_score", fleet["analysis"])
        self.assertEqual(fleet["day"]["healthy_rate"], 50)
        cards = {c["device_id"]: c for c in fleet["devices"]}
        # No stored device_score in the fixture: derived 100 − 8 for the fan fault.
        self.assertEqual(cards["dev-01"]["device_score"], 92)
        self.assertEqual(cards["dev-02"]["device_score"], 100)
        self.assertEqual(fleet["analysis"]["trend"]["counts"]["continuing"], 1)
        self.assertEqual(fleet["runs"]["basic"]["duration_s"], 250)
        self.assertEqual(len(fleet["runs"]["standard"]["devices"]), 2)
        self.assertTrue(fleet["day"]["exports"]["daily_inspection_html"])

    def test_no_credentials_or_local_paths(self) -> None:
        for body in (
            json.dumps(assemble_fleet(self.root, TODAY), ensure_ascii=False),
            json.dumps(assemble_device_dossier(self.root, TODAY, "dev-01"), ensure_ascii=False),
        ):
            for needle in ("secret_rsa", "nmclaw", "C:\\\\private", "raw_path", "backup_path",
                           "raw_dir", "data_dir", "ssh_port", "auth_method"):
                self.assertNotIn(needle, body)

    def test_day_without_data_or_analysis(self) -> None:
        fleet = assemble_fleet(self.root, date(2026, 10, 1))
        self.assertIsNone(fleet["analysis"])
        self.assertIsNone(fleet["runs"]["basic"])
        self.assertEqual(fleet["day"]["day_status"], "no_data")
        self.assertTrue(all(not c["data_present"] for c in fleet["devices"]))
        self.assertTrue(all(c["status"] == "no_data" for c in fleet["devices"]))

    def test_corrupt_device_file_is_skipped(self) -> None:
        _write(self.root / "data" / DAY / "dev-02" / "resources.json", "{not json")
        card = assemble_fleet(self.root, TODAY)["devices"][1]
        self.assertIsNone(card["cpu"])
        self.assertEqual(card["interfaces"]["total"], 4)


class TestDossier(DeckTestCase):
    def test_full_sections(self) -> None:
        d = assemble_device_dossier(self.root, TODAY, "dev-01")
        assert d is not None
        self.assertEqual(d["identity"]["serial_numbers"], ["SN-1", "SN-2"])
        self.assertEqual(d["resources"]["memory"]["slots"][0]["using_percent"], 57.0)
        self.assertEqual(len(d["environment"]["temperature"]["items"]), 2)
        self.assertEqual(d["alarms"]["events"], ["log a", "log b", "log c"])
        self.assertEqual(d["interfaces"]["sample"][0]["name"], "GE1/0/1")
        self.assertEqual(d["config_backup"], {"collected": True, "bytes": 40646})
        self.assertEqual(d["commands"]["basic"]["commands"][1]["error"], "% Incomplete command")
        self.assertNotIn("raw_path", d["commands"]["basic"]["commands"][0])
        self.assertEqual(d["inventory"]["tags"], ["core", "critical"])
        self.assertNotIn("username", d["inventory"])
        an = d["analysis"]
        self.assertEqual(len(an["risks"]), 1)
        self.assertEqual(len(an["alarm_lines"]), 1)
        self.assertEqual(an["recommendations"], ["CORE-SW（10.0.0.1）：现场检查风扇。"])
        self.assertEqual(an["cpu_rank"], 1)
        self.assertEqual(an["trend"]["resources"]["cpu_delta"], 1.0)

    def test_unknown_device(self) -> None:
        self.assertIsNone(assemble_device_dossier(self.root, TODAY, "dev-99"))


class TestTrendAndTimeline(DeckTestCase):
    def test_device_trend_points(self) -> None:
        trend = assemble_device_trend(self.root, "dev-01", TODAY, 3)
        assert trend is not None
        points = trend["points"]
        self.assertEqual([p["date"] for p in points], ["2026-10-28", PREV, DAY])
        self.assertFalse(points[0]["present"])
        self.assertIsNone(points[0]["cpu"])
        self.assertEqual(points[1]["cpu"], 7.0)
        self.assertEqual(points[2]["cpu"], 8.0)
        self.assertEqual(points[2]["temp_max"], 47.0)
        self.assertEqual(points[2]["status"], "warning")
        self.assertIsNone(points[0]["device_score"])
        self.assertEqual(points[2]["device_score"], 92)

    def test_trend_unknown_device(self) -> None:
        self.assertIsNone(assemble_device_trend(self.root, "dev-99", TODAY, 3))

    def test_timeline_series_and_matrix(self) -> None:
        tl = assemble_timeline(self.root, TODAY, 2)
        # PREV is a legacy file: same metric derived from inspected + risks.
        self.assertEqual([p["healthy_rate"] for p in tl["series"]], [50, 50])
        self.assertEqual([p["healthy_devices"] for p in tl["series"]], [1, 1])
        self.assertTrue(all("health_score" not in p for p in tl["series"]))
        self.assertEqual(tl["series"][1]["severity"], {"P1": 1})
        self.assertEqual(tl["series"][1]["runs"]["basic"]["duration_s"], 250)
        self.assertEqual(tl["matrix"]["days"], [PREV, DAY])
        self.assertEqual(len(tl["matrix"]["devices"]), 2)


class TestApi(DeckTestCase):
    def _get(self, path: str) -> tuple[int, Any]:
        resp = dispatch(self.root, "GET", path, today=TODAY)
        try:
            return resp.status, json.loads(resp.body)
        except ValueError:
            return resp.status, resp.body

    def test_routes(self) -> None:
        for path in (
            "/api/days",
            f"/api/fleet?date={DAY}",
            f"/api/timeline?date={DAY}&days=7",
            f"/api/device/dev-01?date={DAY}",
            f"/api/device/dev-01/trend?date={DAY}&days=5",
            "/api/fleet",
        ):
            status, _ = self._get(path)
            self.assertEqual(status, 200, path)

    def test_default_trend_window_is_30(self) -> None:
        _, body = self._get(f"/api/device/dev-01/trend?date={DAY}")
        self.assertEqual(len(body["points"]), 30)

    def test_errors(self) -> None:
        self.assertEqual(self._get("/api/fleet?date=2026-13-01")[0], 400)
        self.assertEqual(self._get(f"/api/timeline?date={DAY}&days=x")[0], 400)
        self.assertEqual(self._get(f"/api/device/dev-99?date={DAY}")[0], 404)
        self.assertEqual(self._get(f"/api/device/dev-99/trend?date={DAY}")[0], 404)
        self.assertEqual(self._get("/api/device/../../etc")[0], 404)
        self.assertEqual(self._get("/api/nope")[0], 404)
        self.assertEqual(dispatch(self.root, "POST", "/api/days").status, 405)

    def test_missing_date_defaults_to_today(self) -> None:
        status, body = self._get("/api/fleet")
        self.assertEqual(status, 200)
        self.assertEqual(body["date"], TODAY.isoformat())

    def test_v1_routes_removed(self) -> None:
        for path in ("/api/overview", "/api/day", "/api/history", "/api/v2/days"):
            self.assertEqual(self._get(path)[0], 404, path)


class TestStaticHost(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_missing_dist_is_structured(self) -> None:
        resp = dispatch(self.root, "GET", "/")
        self.assertEqual(resp.status, 200)
        body = json.loads(resp.body)
        self.assertEqual(body["error"], "frontend_missing")
        self.assertIn("frontend/dist", body["message"])
        self.assertEqual(body["api"], "/api/days")

    def test_serves_dist_with_spa_fallback(self) -> None:
        dist = self.root / "frontend" / "dist"
        _write(dist / "index.html", "<html>deck</html>")
        _write(dist / "assets" / "app.js", "console.log(1)")
        for path in ("/", "/home", "/deck", "/deck/device/dev-01"):
            self.assertEqual(dispatch(self.root, "GET", path).body, b"<html>deck</html>", path)
        js = dispatch(self.root, "GET", "/assets/app.js")
        self.assertIn("javascript", js.content_type)
        self.assertEqual(dispatch(self.root, "GET", "/assets/missing.js").status, 404)

    def test_never_hosts_runtime_dirs(self) -> None:
        _write(self.root / "frontend" / "dist" / "index.html", "<html>deck</html>")
        _write(self.root / "frontend" / "dist" / "data" / "x.json", "{}")
        for path in ("/data/x.json", "/raw/a", "/backups/a.cfg", "/../data/x"):
            self.assertEqual(dispatch(self.root, "GET", path).status, 404, path)


class TestCommittedDist(unittest.TestCase):
    def test_dist_ships_in_repo(self) -> None:
        index = _ROOT / "frontend" / "dist" / "index.html"
        self.assertTrue(index.is_file(), "frontend/dist/index.html must ship in the repo")
        text = index.read_text(encoding="utf-8")
        self.assertIn('src="/assets/', text)
        self.assertNotIn("/v2/", text)
        self.assertNotIn("http://", text.replace("http://www.w3.org", ""))
        self.assertNotIn("https://", text)
        self.assertFalse((_ROOT / "frontend-v2").exists(), "frontend-v2/ was promoted to frontend/")


class TestRecommendationMatch(DeckTestCase):
    def test_hostname_prefix_of_another_device_is_not_matched(self) -> None:
        path = self.root / "reports" / DAY / "analysis.json"
        analysis = json.loads(path.read_text(encoding="utf-8"))
        analysis["recommendations"] = [
            "CORE-SW（10.0.0.1）：现场检查风扇。",
            "CORE-SW-2（10.0.0.9）：补做配置备份。",
        ]
        _write(path, analysis)
        d = assemble_device_dossier(self.root, TODAY, "dev-01")
        assert d is not None
        self.assertEqual(d["analysis"]["recommendations"], ["CORE-SW（10.0.0.1）：现场检查风扇。"])


if __name__ == "__main__":
    unittest.main()
