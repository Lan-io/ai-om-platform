"""Tests for analysis engine and HTML daily report (no live collection)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis import analyze_day, load_day, parse_alarm_line  # noqa: E402
from aion.analysis.risk_age import parse_device_recorded_time  # noqa: E402
from aion.report import ReportError, generate_daily_report, main  # noqa: E402


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _inventory_row(
    device_id: str,
    hostname: str,
    ip: str,
    *,
    vendor: str = "Huawei",
    role: str = "access",
    tags: list[str] | None = None,
) -> dict:
    return {
        "id": device_id,
        "hostname": hostname,
        "management_ip": ip,
        "vendor": vendor,
        "role": role,
        "device_type": "switch",
        "enabled": True,
        "tags": tags or [],
    }


def _mini_day(root: Path, day: str = "2026-02-01") -> Path:
    """Core fail + high CPU + NTP unsync, as required by P3T2."""
    _write_json(
        root / "docs" / "device-inventory.json",
        [
            _inventory_row(
                "core-01",
                "CORE-SW-1",
                "10.0.0.1",
                role="core",
                tags=["critical"],
            ),
            _inventory_row("acc-01", "ACC-SW-1", "10.0.0.2", role="access"),
            _inventory_row("acc-02", "ACC-SW-2", "10.0.0.3", role="access"),
        ],
    )
    day_dir = root / "data" / day
    _write_json(
        day_dir / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": 3,
            "succeeded_count": 2,
            "failed_count": 1,
            "skipped_count": 0,
            "started_at": f"{day} 02:30:00",
            "finished_at": f"{day} 02:31:00",
            "devices": [
                {
                    "device_id": "core-01",
                    "hostname": "CORE-SW-1",
                    "vendor": "Huawei",
                    "status": "fail",
                    "message": "SSH timeout",
                },
                {
                    "device_id": "acc-01",
                    "hostname": "ACC-SW-1",
                    "vendor": "Huawei",
                    "status": "ok",
                    "message": "OK",
                },
                {
                    "device_id": "acc-02",
                    "hostname": "ACC-SW-2",
                    "vendor": "Huawei",
                    "status": "ok",
                    "message": "OK",
                },
            ],
        },
    )
    _write_json(
        day_dir / "acc-01" / "identity.json",
        {"hostname": "ACC-SW-1"},
    )
    _write_json(
        day_dir / "acc-01" / "resources.json",
        {
            "cpu": {"system_cpu_usage_percent": 91.0},
            "memory": {"memory_using_percent": 12.0},
        },
    )
    _write_json(
        day_dir / "acc-01" / "config_backup.json",
        {"collected": True},
    )
    _write_json(
        day_dir / "acc-02" / "identity.json",
        {"hostname": "ACC-SW-2"},
    )
    _write_json(
        day_dir / "acc-02" / "clock.json",
        {"ntp_synchronized": False, "ntp_detail": "unsynchronized; stratum=16"},
    )
    _write_json(
        day_dir / "acc-02" / "config_backup.json",
        {"collected": True},
    )
    return day_dir


class TestDailyReportCli(unittest.TestCase):
    def test_missing_data_dir_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = main(["--date", "2026-01-01", "--root", str(root)])
            self.assertEqual(code, 2)
            self.assertFalse((root / "reports" / "2026-01-01" / "analysis.json").exists())
            self.assertFalse(
                (root / "reports" / "2026-01-01" / "daily_inspection.html").exists()
            )

    def test_invalid_date_exits_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                main(["--date", "2026/01/01", "--root", tmp])
            self.assertEqual(ctx.exception.code, 2)

    def test_empty_day_dir_writes_formal_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "2026-01-02").mkdir(parents=True)
            code = main(["--date", "2026-01-02", "--root", str(root)])
            self.assertEqual(code, 0)
            analysis = json.loads(
                (root / "reports" / "2026-01-02" / "analysis.json").read_text(
                    encoding="utf-8"
                )
            )
            html = (root / "reports" / "2026-01-02" / "daily_inspection.html").read_text(
                encoding="utf-8"
            )
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
            self.assertEqual(analysis["risk_level"], "LOW")
            self.assertFalse(analysis["profiles"]["basic"]["present"])
            self.assertFalse(analysis["profiles"]["standard"]["present"])
            self.assertIn("拂晓简报", html)
            self.assertIn("未调用模型", html)

    def test_p0_p2_p3_and_html_uses_hostname(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _mini_day(root, "2026-02-01")
            outputs = generate_daily_report(
                date(2026, 2, 1),
                root=root,
                generated_at=datetime(2026, 2, 1, 8, 0, 0),
            )
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            md = outputs.markdown.read_text(encoding="utf-8") if outputs.markdown else ""

            sevs = {(r["severity"], r["code"], r["hostname"]) for r in analysis["risks"]}
            self.assertIn(("P0", "collect_fail", "CORE-SW-1"), sevs)
            self.assertIn(("P2", "cpu_critical", "ACC-SW-1"), sevs)
            self.assertIn(("P3", "ntp_unsync", "ACC-SW-2"), sevs)
            self.assertEqual(analysis["risk_level"], "CRITICAL")
            self.assertGreater(sum(r["deduction"] for r in analysis["risks"]), 0)
            self.assertTrue(analysis["risks"])
            for risk in analysis["risks"]:
                self.assertTrue(risk["problem"])
                self.assertTrue(risk["impact"])
                self.assertTrue(risk["recommendation"])

            self.assertIn("CORE-SW-1", html)
            self.assertIn("10.0.0.1", html)
            self.assertIn("ACC-SW-1", html)
            self.assertIn("拂晓简报", html)
            self.assertNotIn("<th>device_id</th>", html.lower())
            self.assertNotIn("<th>设备ID</th>", html)
            self.assertIn("<th>主机名</th>", html)
            self.assertIn("未调用模型", html)
            self.assertNotIn("ntc", html.lower())

            self.assertIn("CORE-SW-1", md)
            self.assertIn("调试", md)

    def test_cpu_90_is_p2_not_also_p3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-02-02"
            _write_json(
                day_dir / "acc-01" / "resources.json",
                {
                    "cpu": {"system_cpu_usage_percent": 90.0},
                    "memory": {"memory_using_percent": 81.0},
                },
            )
            snapshot = load_day(date(2026, 2, 2), root=root)
            analysis = analyze_day(snapshot)
            codes = [r["code"] for r in analysis["risks"]]
            self.assertIn("cpu_critical", codes)
            self.assertNotIn("cpu_high", codes)
            self.assertIn("mem_high", codes)
            self.assertNotIn("mem_critical", codes)

    def test_critical_backup_is_p1_access_backup_is_p3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row(
                        "core-01",
                        "CORE-SW-1",
                        "10.0.0.1",
                        role="core",
                        tags=["critical"],
                    ),
                    _inventory_row("acc-01", "ACC-SW-1", "10.0.0.2"),
                ],
            )
            day_dir = root / "data" / "2026-02-03"
            _write_json(day_dir / "core-01" / "config_backup.json", {"collected": False})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": False})
            analysis = analyze_day(load_day(date(2026, 2, 3), root=root))
            by_host = {r["hostname"]: r for r in analysis["risks"] if r["code"] == "backup_missing"}
            self.assertEqual(by_host["CORE-SW-1"]["severity"], "P1")
            self.assertEqual(by_host["ACC-SW-1"]["severity"], "P3")

    def test_generate_raises_when_day_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ReportError):
                generate_daily_report(date(2099, 1, 1), root=Path(tmp))

    def test_backup_cfg_on_disk_not_flagged_when_collected_false(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-03-01"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": False})
            cfg = root / "backups" / "2026-03-01" / "acc-01.cfg"
            cfg.parent.mkdir(parents=True)
            cfg.write_text("hostname ACC-SW-1\n", encoding="utf-8")
            analysis = analyze_day(load_day(date(2026, 3, 1), root=root))
            self.assertEqual(analysis["counts"]["backup_missing"], 0)
            self.assertFalse(
                any(r.get("code") == "backup_missing" for r in analysis["risks"])
            )

    def test_backup_missing_when_no_json_and_no_cfg(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-03-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            analysis = analyze_day(load_day(date(2026, 3, 2), root=root))
            self.assertEqual(analysis["counts"]["backup_missing"], 1)
            codes = [r["code"] for r in analysis["risks"]]
            self.assertIn("backup_missing", codes)

    def test_empty_power_slot_is_not_a_risk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("agg-psu", "AGG-PSU", "10.0.1.1", role="aggregation"),
                    _inventory_row(
                        "core-crit",
                        "CORE-CRIT",
                        "10.0.1.2",
                        role="core",
                        tags=["critical"],
                    ),
                ],
            )
            day = "2026-03-03"
            _write_json(
                root / "data" / day / "agg-psu" / "alarms.json",
                {
                    "active_count": 2,
                    "max_severity": "INFO",
                    "active_sample": [
                        "-      -     INFO    Power 2 is absent.",
                        "-      -     INFO    Power 3 is absent.",
                    ],
                },
            )
            _write_json(
                root / "data" / day / "core-crit" / "alarms.json",
                {
                    "active_count": 1,
                    "active_sample": [
                        "1/Independent/2022-06-01 19:59:25+08:00/-/0xffdc2002/"
                        "hwChassisFail/Critical/Start/ OID 1.3.6.1.4.1.2011.5.25.219.2.1.3 "
                        'The chassis partially failed. (EntPhysicalName="CHASSIS 1")'
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 3, 3), root=root))
            alarm_risks = [r for r in analysis["risks"] if str(r.get("code", "")).startswith("alarm_")]
            hosts = {r["hostname"] for r in alarm_risks}
            self.assertNotIn("AGG-PSU", hosts)
            self.assertFalse(any(r["code"] == "alarm_power_absent" for r in alarm_risks))
            crit = next(r for r in alarm_risks if r["hostname"] == "CORE-CRIT")
            self.assertEqual(crit["severity"], "P1")
            self.assertIn("机框", crit["problem"])
            self.assertNotIn("0xffdc", crit["problem"])

    def test_alarm_html_has_sample_deduction_and_not_generic_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("acc-01", "ACC-SW-1", "10.0.0.2", role="aggregation"),
                    _inventory_row("acc-ok", "ACC-OK", "10.0.0.4"),
                ],
            )
            day_dir = root / "data" / "2026-03-04"
            _write_json(
                day_dir / "summary_basic.json",
                {
                    "profile": "basic",
                    "eligible_count": 2,
                    "succeeded_count": 2,
                    "failed_count": 0,
                    "skipped_count": 0,
                    "devices": [
                        {
                            "device_id": "acc-01",
                            "hostname": "ACC-SW-1",
                            "status": "ok",
                        },
                        {
                            "device_id": "acc-ok",
                            "hostname": "ACC-OK",
                            "status": "ok",
                        },
                    ],
                },
            )
            sample = (
                "7/Independent/2025-12-25 08:51:29+08:00/-/0x40c12014/"
                "hwPortPhysicalEthHalfDuplexAlarm/Warning/Start/OID "
                "1.3.6.1.4.1.2011.5.25.129.2.5.11 The port works in half duplex mode. "
                "(EntPhysicalName=GigabitEthernet0/0/39)"
            )
            _write_json(
                day_dir / "acc-01" / "alarms.json",
                {"active_count": 1, "active_sample": [sample]},
            )
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
            _write_json(day_dir / "acc-ok" / "identity.json", {"hostname": "ACC-OK"})
            _write_json(
                day_dir / "acc-ok" / "resources.json",
                {
                    "cpu": {"system_cpu_usage_percent": 10.0},
                    "memory": {"memory_using_percent": 20.0},
                },
            )
            _write_json(day_dir / "acc-ok" / "config_backup.json", {"collected": True})
            outputs = generate_daily_report(date(2026, 3, 4), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            alarm_risks = [r for r in analysis["risks"] if str(r["code"]).startswith("alarm_")]
            self.assertTrue(alarm_risks)
            self.assertIn("半双工", alarm_risks[0]["problem"])
            self.assertIsInstance(alarm_risks[0]["deduction"], int)
            self.assertNotIn("设备已上报未清除告警", alarm_risks[0]["impact"])
            self.assertNotIn("按告警内容评估是否需现场或远程处理", alarm_risks[0]["recommendation"])
            self.assertIn("half duplex", html.lower())
            self.assertRegex(html, r"−\s*\d+")
            self.assertIn("ACC-OK", html)
            self.assertIn("巡检设备一览", html)
            self.assertIn("<svg", html.lower())
            self.assertIn("chart-pie", html)
            self.assertIn("chart-bar", html)
            pie_ok = next(
                s["value"] for s in analysis["charts"]["outcome"] if s["key"] == "ok"
            )
            self.assertEqual(pie_ok, 1)
            pie_parse = next(
                s["value"]
                for s in analysis["charts"]["outcome"]
                if s["key"] == "parse_warning"
            )
            self.assertEqual(pie_parse, 0)
            self.assertFalse(
                any(
                    w.get("device_id") == "acc-ok"
                    for w in analysis.get("parse_warnings") or []
                )
            )
            self.assertEqual(analysis["counts"]["inspected"], 2)
            recs = " ".join(analysis["recommendations"])
            self.assertIn("ACC-SW-1", recs)
            self.assertIn("10.0.0.2", recs)
            self.assertIn("青岛市教育装备与信息技术中心", html)
            self.assertIn("18678958207", html)

    def test_shutdown_and_empty_optic_and_access_hd_filtered(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("fw-01", "FW-1", "10.1.0.1", role="aggregation"),
                    _inventory_row("acc-hd", "ACC-HD", "10.1.0.2", role="access"),
                    _inventory_row("agg-hd", "AGG-HD", "10.1.0.3", role="aggregation"),
                    _inventory_row("core-log", "CORE-LOG", "10.1.0.4", role="core"),
                ],
            )
            day = "2026-04-01"
            _write_json(
                root / "data" / day / "fw-01" / "alarms.json",
                {
                    "active_count": 4,
                    "active_sample": [
                        'PortDownReason="SHUTDOWN" EntPhysicalName="GigabitEthernet4/1/4"',
                        'hwOpticalRemove/Critical/Start The optical module is removed. '
                        '(EntPhysicalName="GigabitEthernet4/1/4")',
                        'hwOpticalRemove/Critical/Start The optical module is removed. '
                        '(EntPhysicalName="GigabitEthernet4/1/7")',
                        'hwPortDown/Major PortDownReason="TRANSCEIVER_OFFLINE" '
                        'EntPhysicalName="40GE1/1/1"',
                    ],
                },
            )
            _write_json(
                root / "data" / day / "acc-hd" / "alarms.json",
                {
                    "active_count": 1,
                    "active_sample": [
                        "hwPortPhysicalEthHalfDuplexAlarm/Warning/Start "
                        "The port works in half duplex mode. "
                        "(EntPhysicalName=GigabitEthernet0/0/39)"
                    ],
                },
            )
            _write_json(
                root / "data" / day / "agg-hd" / "alarms.json",
                {
                    "active_count": 1,
                    "active_sample": [
                        "hwPortPhysicalEthHalfDuplexAlarm/Warning/Start "
                        "The port works in half duplex mode. "
                        "(EntPhysicalName=GigabitEthernet1/0/1)"
                    ],
                },
            )
            _write_json(
                root / "data" / day / "core-log" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "Aug 18 2026 10:00:00 CORE-LOG IFPDT/4/IF_STATE:"
                        "Interface GigabitEthernet0/0/8 has turned into DOWN state."
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 4, 1), root=root))
            codes_by_host: dict[str, list[str]] = {}
            for risk in analysis["risks"]:
                codes_by_host.setdefault(risk["hostname"], []).append(risk["code"])
            fw_codes = codes_by_host.get("FW-1", [])
            self.assertNotIn("alarm_port_down", fw_codes)
            self.assertNotIn("alarm_optical_remove", fw_codes)
            self.assertNotIn("alarm_optical_invalid", fw_codes)
            self.assertNotIn("alarm_half_duplex", codes_by_host.get("ACC-HD", []))
            self.assertIn("alarm_half_duplex", codes_by_host.get("AGG-HD", []))
            self.assertIn("alarm_port_down", codes_by_host.get("CORE-LOG", []))
            recs = " ".join(analysis["recommendations"])
            self.assertIn("AGG-HD", recs)
            self.assertIn("10.1.0.3", recs)
            html = generate_daily_report(date(2026, 4, 1), root=root).html.read_text(
                encoding="utf-8"
            )
            self.assertIn("青岛市教育装备与信息技术中心", html)
            self.assertIn("18678958207", html)
            self.assertIn("AGG-HD", html)
            self.assertIn("10.1.0.3", html)

    def test_ninth_active_los_line_is_a_risk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("fw-01", "FW-LOS", "10.3.0.1", role="aggregation")],
            )
            samples = [
                f'{i}/Independent/2022-01-01 00:00:00+08:00/-/x/'
                f"hwOpticalRemove/Critical/Start The optical module is removed. "
                f'(EntPhysicalName="GigabitEthernet0/0/{i}")'
                for i in range(1, 9)
            ]
            samples.append(
                '309825/Independent/2026-08-18 11:01:24+08:00/-/0xffdc204a/'
                "hwPortDown/Major/Start/ The physical status of the port "
                'changed to Down. (EntPhysicalName="GigabitEthernet4/0/8", '
                'PortDownReason="LOS")'
            )
            _write_json(
                root / "data" / "2026-04-03" / "fw-01" / "alarms.json",
                {
                    "active_count": 9,
                    "active_sample": samples,
                    "recent_log_sample": [],
                },
            )
            analysis = analyze_day(load_day(date(2026, 4, 3), root=root))
            problems = " ".join(r.get("problem", "") + " " + r.get("sample", "") for r in analysis["risks"])
            self.assertIn("GigabitEthernet4/0/8", problems)
            self.assertTrue(
                any(r["code"] == "alarm_port_down" for r in analysis["risks"])
            )
            self.assertFalse(
                any(r["code"] == "alarm_optical_remove" for r in analysis["risks"])
            )

    def test_resumed_rx_power_log_is_not_a_risk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("fw-01", "FW-1", "10.3.0.2", role="aggregation")],
            )
            _write_json(
                root / "data" / "2026-04-04" / "fw-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "Aug 18 2026 11:01:50 %%01SRM/2/NODERESUME(l): "
                        "PIC0 of LPU 4: Low Rx Pow WRN of Optical8 resumed."
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 4, 4), root=root))
            self.assertFalse(
                any(str(r.get("code", "")).startswith("alarm_") for r in analysis["risks"])
            )

    def test_same_port_repeated_down_counts_once(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-flap", "ACC-FLAP", "10.4.0.1", role="access")],
            )
            _write_json(
                root / "data" / "2026-04-05" / "acc-flap" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "Aug 18 2026 14:33:35+08:00 ACC-FLAP "
                        "Interface GigabitEthernet0/0/29 has turned into DOWN state.",
                        "Aug 18 2026 14:34:15+08:00 ACC-FLAP "
                        "Interface GigabitEthernet0/0/29 has turned into DOWN state.",
                    ],
                },
            )
            outputs = generate_daily_report(date(2026, 4, 5), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            downs = [r for r in analysis["risks"] if r["code"] == "alarm_port_down"]
            self.assertEqual(len(downs), 1)
            self.assertEqual(int(downs[0]["repeat_count"]), 2)
            self.assertIn("2 次 up/down", downs[0]["problem"])
            self.assertNotIn("%%01IFPDT", downs[0]["problem"])
            self.assertNotIn("14:34:15", downs[0]["problem"])
            lines = [r for r in analysis["alarm_lines"] if r["code"] == "alarm_port_down"]
            self.assertEqual(len(lines), 1)
            self.assertIn("has turned into DOWN", lines[0]["sample"])
            self.assertIn("当日 2 次 up/down", html)
            self.assertNotIn("配置备份缺失", html)
            self.assertIn("配置备份", analysis["backup_summary"])
            self.assertIn(analysis["backup_summary"], html)

    def test_rx_power_log_is_optical_not_power_fault(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("fw-01", "FW-1", "10.2.0.1", role="aggregation")],
            )
            _write_json(
                root / "data" / "2026-04-02" / "fw-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        'Slot=4;PIC0 of LPU 4 is failed, perhaps Low Rx Pow WRN of Optical8 '
                        'is abnormal. (Reason="PIC0 ESFP8 RX power low warning.")'
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
            codes = [r["code"] for r in analysis["risks"] if r["hostname"] == "FW-1"]
            self.assertIn("alarm_optical_rx_low", codes)
            self.assertNotIn("alarm_power_fault", codes)

    def test_h3c_and_dptech_port_down_enter_risk_admin_down_filtered(self) -> None:
        """A2+B5: H3C/DPtech unplanned Down is typed; Administratively DOWN is not."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row(
                        "h3c-01",
                        "H3C-AGG",
                        "10.5.0.1",
                        vendor="H3C",
                        role="aggregation",
                    ),
                    _inventory_row(
                        "dp-01",
                        "DP-LSW",
                        "10.5.0.2",
                        vendor="DPtech",
                        role="aggregation",
                    ),
                    _inventory_row(
                        "h3c-admin",
                        "H3C-ADMIN",
                        "10.5.0.3",
                        vendor="H3C",
                        role="aggregation",
                    ),
                ],
            )
            day = "2026-05-01"
            _write_json(
                root / "data" / day / "h3c-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "%Aug 18 10:00:00:000 2026 H3C-AGG IFNET/3/PHY_UPDOWN: "
                        "Ten-GigabitEthernet1/0/24 link status is DOWN."
                    ],
                },
            )
            _write_json(
                root / "data" / day / "dp-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "| 2026-08-18 10:00:00  | Critical | ifmd | "
                        "接口tengige1_0_1当前状态:down",
                        "tengige1_0_2 is DOWN",
                    ],
                },
            )
            _write_json(
                root / "data" / day / "h3c-admin" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "recent_log_sample": [
                        "%Aug 18 10:01:00:000 2026 H3C-ADMIN IFNET/5/LINK_UPDOWN: "
                        "Ten-GigabitEthernet1/0/8 is Administratively DOWN."
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 5, 1), root=root))
            by_host: dict[str, list[dict]] = {}
            for risk in analysis["risks"]:
                by_host.setdefault(risk["hostname"], []).append(risk)

            h3c_codes = [r["code"] for r in by_host.get("H3C-AGG", [])]
            self.assertIn("alarm_port_down", h3c_codes)
            h3c_down = next(r for r in by_host["H3C-AGG"] if r["code"] == "alarm_port_down")
            self.assertNotEqual(h3c_down.get("alarm_kind"), "other")
            blob = " ".join(
                str(h3c_down.get(k) or "")
                for k in ("problem", "sample", "sample_full")
            )
            self.assertIn("Ten-GigabitEthernet1/0/24", blob)

            dp_codes = [r["code"] for r in by_host.get("DP-LSW", [])]
            self.assertIn("alarm_port_down", dp_codes)
            dp_down = next(r for r in by_host["DP-LSW"] if r["code"] == "alarm_port_down")
            self.assertNotEqual(dp_down.get("alarm_kind"), "other")
            dp_blob = " ".join(
                str(dp_down.get(k) or "")
                for k in ("problem", "sample", "sample_full")
            )
            self.assertTrue(
                "tengige1_0_1" in dp_blob or "tengige1_0_2" in dp_blob,
                dp_blob,
            )

            admin_codes = [r["code"] for r in by_host.get("H3C-ADMIN", [])]
            self.assertNotIn("alarm_port_down", admin_codes)
            self.assertFalse(
                any(str(c).startswith("alarm_") for c in admin_codes),
                admin_codes,
            )

    def test_same_kind_group_follows_heaviest_not_first(self) -> None:
        """A7: INFO then ERROR of kind=other → group severity/deduction from ERROR."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row(
                        "agg-mix",
                        "AGG-MIX",
                        "10.6.0.1",
                        role="aggregation",
                    )
                ],
            )
            info_line = "INFO Slot 3 widget threshold crossed."
            error_line = "ERROR Slot 3 widget threshold crossed."
            info_finding = parse_alarm_line(info_line)
            error_finding = parse_alarm_line(error_line)
            self.assertIsNotNone(info_finding)
            self.assertIsNotNone(error_finding)
            assert info_finding is not None and error_finding is not None
            self.assertEqual(info_finding.kind, error_finding.kind)
            self.assertEqual(info_finding.kind, "other")
            self.assertNotEqual(info_finding.severity, error_finding.severity)

            _write_json(
                root / "data" / "2026-05-02" / "agg-mix" / "alarms.json",
                {
                    "active_count": 2,
                    "active_sample": [info_line, error_line],
                    "recent_log_sample": [],
                },
            )
            _write_json(
                root / "data" / "2026-05-02" / "agg-mix" / "config_backup.json",
                {"collected": True},
            )
            analysis = analyze_day(load_day(date(2026, 5, 2), root=root))
            groups = [r for r in analysis["risks"] if r.get("code") == "alarm_other"]
            self.assertEqual(len(groups), 1)
            group = groups[0]
            self.assertEqual(group["severity"], error_finding.severity)
            self.assertEqual(group["deduction"], error_finding.deduction)
            self.assertNotEqual(group["severity"], info_finding.severity)
            self.assertNotEqual(group["deduction"], info_finding.deduction)

    def test_meta_without_summary_is_incomplete_batch(self) -> None:
        """LAN-108: written meta, missing summary → 批次未完成, counts from meta only.

        LAN-125: the device row status is now backfilled from the same meta
        (success → ok, otherwise fail → collect_fail), source ``meta``.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("dev-01", "SW-1", "10.1.0.1"),
                    _inventory_row("dev-02", "SW-2", "10.1.0.2"),
                    _inventory_row("dev-03", "SW-3", "10.1.0.3"),
                    _inventory_row("dev-04", "SW-4", "10.1.0.4"),
                ],
            )
            day_dir = root / "data" / "2026-09-22"
            metas = [
                ("dev-01", True, "2026-09-22 02:30:02", "2026-09-22 02:30:13"),
                ("dev-02", True, "2026-09-22 02:30:13", "2026-09-22 02:30:21"),
                ("dev-03", False, "2026-09-22 02:31:03", "2026-09-22 03:33:55"),
            ]
            for device_id, success, started, finished in metas:
                _write_json(
                    day_dir / device_id / "meta_basic.json",
                    {
                        "device_id": device_id,
                        "profile": "basic",
                        "success": success,
                        "started_at": started,
                        "finished_at": finished,
                        "error": None if success else "One or more required commands failed",
                    },
                )
            self.assertFalse((day_dir / "summary_basic.json").exists())
            analysis = analyze_day(load_day(date(2026, 9, 22), root=root))
            html = generate_daily_report(date(2026, 9, 22), root=root).html.read_text(
                encoding="utf-8"
            )
            basic = analysis["profiles"]["basic"]
            standard = analysis["profiles"]["standard"]
            self.assertFalse(basic["present"])
            self.assertTrue(basic["incomplete"])
            self.assertEqual(basic["source"], "meta_basic.json")
            self.assertEqual(basic["eligible"], 3)
            self.assertEqual(basic["succeeded"], 2)
            self.assertEqual(basic["failed"], 1)
            self.assertEqual(basic["skipped"], 0)
            self.assertEqual(basic["started_at"], "2026-09-22 02:30:02")
            self.assertEqual(basic["finished_at"], "2026-09-22 03:33:55")
            self.assertFalse(standard["present"])
            self.assertFalse(standard["incomplete"])
            self.assertEqual(standard["eligible"], 0)
            self.assertEqual(standard["succeeded"], 0)
            by_id = {row["device_id"]: row for row in analysis["inspected"]}
            self.assertEqual(by_id["dev-01"]["basic_status"], "ok")
            self.assertEqual(by_id["dev-02"]["basic_status"], "ok")
            self.assertEqual(by_id["dev-03"]["basic_status"], "fail")
            for device_id in ("dev-01", "dev-02", "dev-03"):
                self.assertEqual(by_id[device_id]["basic_status_source"], "meta")
                self.assertIsNone(by_id[device_id]["standard_status_source"])
            self.assertNotIn("dev-04", by_id)
            fails = [r for r in analysis["risks"] if r["code"] == "collect_fail"]
            self.assertEqual([r["device_id"] for r in fails], ["dev-03"])
            self.assertEqual(fails[0]["severity"], "P1")
            self.assertIn("One or more required commands failed", fails[0]["problem"])
            self.assertIn("批次未完成 · meta", html)
            self.assertRegex(
                html,
                r"<td>basic</td>\s*<td>批次未完成</td>\s*<td>3</td>\s*<td>2</td>\s*<td>1</td>\s*<td>0</td>",
            )
            self.assertIn("2/3 · 汇总未写出", html)
            self.assertRegex(html, r"<td>standard</td>\s*<td>未采集</td>")
            self.assertNotRegex(
                html,
                r"<td>basic</td>\s*<td>未采集</td>",
            )

    def test_no_summary_and_no_meta_stays_not_collected(self) -> None:
        """A device directory without meta_<profile>.json is still 未采集."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("dev-01", "SW-1", "10.1.0.1")],
            )
            day_dir = root / "data" / "2026-09-23"
            _write_json(
                day_dir / "dev-01" / "resources.json",
                {"cpu": {"system_cpu_usage_percent": 10.0}},
            )
            _write_json(
                day_dir / "dev-01" / "meta.json",
                {"profile": "basic", "success": True},
            )
            analysis = analyze_day(load_day(date(2026, 9, 23), root=root))
            html = generate_daily_report(date(2026, 9, 23), root=root).html.read_text(
                encoding="utf-8"
            )
            for name in ("basic", "standard"):
                block = analysis["profiles"][name]
                self.assertFalse(block["present"])
                self.assertFalse(block["incomplete"])
                self.assertEqual(block["eligible"], 0)
                self.assertEqual(block["succeeded"], 0)
                self.assertEqual(block["failed"], 0)
            row = analysis["inspected"][0]
            self.assertEqual(row["basic_status"], "data")
            self.assertEqual(row["standard_status"], "data")
            self.assertRegex(html, r"<td>basic</td>\s*<td>未采集</td>")
            self.assertRegex(html, r"<td>standard</td>\s*<td>未采集</td>")
            self.assertIn("无该批次", html)
            self.assertNotIn("批次未完成", html)

    def test_summary_counts_win_when_summary_and_meta_both_exist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("dev-01", "SW-1", "10.1.0.1"),
                    _inventory_row("dev-02", "SW-2", "10.1.0.2"),
                ],
            )
            day_dir = root / "data" / "2026-09-24"
            _write_json(
                day_dir / "summary_basic.json",
                {
                    "profile": "basic",
                    "eligible_count": 2,
                    "succeeded_count": 2,
                    "failed_count": 0,
                    "skipped_count": 0,
                    "started_at": "2026-09-24 02:30:00",
                    "finished_at": "2026-09-24 02:34:00",
                    "devices": [
                        {"device_id": "dev-01", "status": "ok", "message": "OK"},
                        {"device_id": "dev-02", "status": "ok", "message": "OK"},
                    ],
                },
            )
            _write_json(
                day_dir / "dev-01" / "meta_basic.json",
                {"profile": "basic", "success": False},
            )
            analysis = analyze_day(load_day(date(2026, 9, 24), root=root))
            html = generate_daily_report(date(2026, 9, 24), root=root).html.read_text(
                encoding="utf-8"
            )
            basic = analysis["profiles"]["basic"]
            self.assertTrue(basic["present"])
            self.assertFalse(basic["incomplete"])
            self.assertEqual(basic["succeeded"], 2)
            self.assertEqual(basic["failed"], 0)
            self.assertEqual(basic["source"], "summary_basic.json")
            by_id = {row["device_id"]: row for row in analysis["inspected"]}
            self.assertEqual(by_id["dev-01"]["basic_status"], "ok")
            self.assertRegex(html, r"<td>basic</td>\s*<td>已采集</td>")
            self.assertNotIn("批次未完成", html)


class TestParseWarnings(unittest.TestCase):
    """P4T1: corrupt JSON and unparsed log timestamps must be visible, not silent."""

    def test_corrupt_json_emits_warning_not_silent_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-06-01"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
            (day_dir / "acc-01" / "resources.json").write_text(
                "{not-json", encoding="utf-8"
            )
            snapshot = load_day(date(2026, 6, 1), root=root)
            rec = next(d for d in snapshot.devices if d.device_id == "acc-01")
            codes = [w["code"] for w in rec.parse_warnings]
            self.assertIn("json_invalid", codes)
            self.assertIsNone(rec.cpu_percent)
            outputs = generate_daily_report(date(2026, 6, 1), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            warning_codes = [w["code"] for w in analysis["parse_warnings"]]
            self.assertIn("json_invalid", warning_codes)
            self.assertTrue(
                any(w.get("file") == "resources.json" for w in analysis["parse_warnings"])
            )
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
            self.assertFalse(
                any(r.get("code") == "json_invalid" for r in analysis["risks"])
            )
            self.assertIn("解析提示", html)
            self.assertIn("resources.json", html)
            self.assertIn("badge-P3", html)

    def test_unparsed_log_timestamps_emit_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-06-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
            _write_json(
                day_dir / "acc-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "log_count": 4,
                    "recent_log_count": 4,
                    "recent_log_last_24h_count": 0,
                    "recent_log_sample": [],
                    "time_filter": "none",
                },
            )
            snapshot = load_day(date(2026, 6, 2), root=root)
            rec = snapshot.devices[0]
            self.assertIn(
                "log_timestamps_unparsed",
                [w["code"] for w in rec.parse_warnings],
            )
            analysis = json.loads(
                generate_daily_report(date(2026, 6, 2), root=root).analysis.read_text(
                    encoding="utf-8"
                )
            )
            codes = [w["code"] for w in analysis["parse_warnings"]]
            self.assertIn("log_timestamps_unparsed", codes)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
            self.assertFalse(
                any(
                    r.get("code") == "log_timestamps_unparsed"
                    for r in analysis["risks"]
                )
            )

    def test_empty_logs_do_not_emit_timestamp_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-06-03"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
            _write_json(
                day_dir / "acc-01" / "alarms.json",
                {
                    "active_count": 0,
                    "active_sample": [],
                    "log_count": 0,
                    "recent_log_count": 0,
                    "recent_log_last_24h_count": 0,
                    "recent_log_sample": [],
                    "time_filter": "none",
                },
            )
            snapshot = load_day(date(2026, 6, 3), root=root)
            rec = snapshot.devices[0]
            self.assertNotIn(
                "log_timestamps_unparsed",
                [w["code"] for w in rec.parse_warnings],
            )
            analysis = json.loads(
                generate_daily_report(date(2026, 6, 3), root=root).analysis.read_text(
                    encoding="utf-8"
                )
            )
            self.assertFalse(
                any(
                    w.get("code") == "log_timestamps_unparsed"
                    for w in analysis.get("parse_warnings") or []
                )
            )
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)


def _write_cfg(root: Path, day: str, device_id: str, text: str) -> Path:
    path = root / "backups" / day / f"{device_id}.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _inspect_backup_pair(prev_cfg: str, today_cfg: str) -> tuple[dict, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_json(
            root / "docs" / "device-inventory.json",
            [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
        )
        day_dir = root / "data" / "2026-04-02"
        _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
        _write_cfg(root, "2026-03-28", "acc-01", prev_cfg)
        _write_cfg(root, "2026-04-02", "acc-01", today_cfg)
        analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
        return analysis["inspected"][0], analysis


class TestBackupContinuity(unittest.TestCase):
    def test_missing_today_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
            row = analysis["inspected"][0]
            self.assertFalse(row["backup_present"])
            self.assertEqual(row["backup_status"], "missing_today")
            self.assertEqual(row["backup_status_label"], "缺当日")
            self.assertEqual(row["backup_change_summary"], "")
            self.assertEqual(analysis["counts"]["backup_missing"], 1)
            self.assertTrue(
                any(r.get("code") == "backup_missing" for r in analysis["risks"])
            )

    def test_present_without_previous_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
            _write_cfg(root, "2026-04-02", "acc-01", "hostname ACC-SW-1\n")
            analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
            row = analysis["inspected"][0]
            self.assertTrue(row["backup_present"])
            self.assertEqual(row["backup_status"], "present")
            self.assertEqual(row["backup_status_label"], "有备份")
            self.assertIsNone(row["backup_previous_date"])
            self.assertEqual(analysis["counts"]["backup_missing"], 0)
            self.assertFalse(
                any(r.get("code") == "backup_missing" for r in analysis["risks"])
            )

    def test_unchanged_vs_previous_backup_day(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            body = "hostname ACC-SW-1\ninterface GigabitEthernet0/0/1\n"
            _write_cfg(root, "2026-03-28", "acc-01", body)
            _write_cfg(root, "2026-04-02", "acc-01", body)
            analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
            row = analysis["inspected"][0]
            self.assertEqual(row["backup_status"], "unchanged")
            self.assertEqual(row["backup_status_label"], "与上次相同")
            self.assertEqual(row["backup_previous_date"], "2026-03-28")
            self.assertEqual(analysis["counts"]["backup_changed"], 0)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_changed_short_summary_not_full_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            unique = "UNIQUE_TOKEN_" + ("X" * 400)
            _write_cfg(root, "2026-03-28", "acc-01", "hostname ACC-SW-1\n")
            _write_cfg(
                root,
                "2026-04-02",
                "acc-01",
                f"hostname ACC-SW-1\n{unique}\n",
            )
            outputs = generate_daily_report(date(2026, 4, 2), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            row = analysis["inspected"][0]
            self.assertEqual(row["backup_status"], "changed")
            self.assertEqual(row["backup_status_label"], "有变更")
            self.assertEqual(row["backup_previous_date"], "2026-03-28")
            summary = row["backup_change_summary"]
            self.assertIn("+1/-0", summary)
            self.assertLessEqual(len(summary), 80)
            dumped = json.dumps(analysis, ensure_ascii=False)
            self.assertNotIn(unique, dumped)
            self.assertNotIn(unique, html)
            self.assertIn("有变更", html)
            self.assertEqual(analysis["counts"]["backup_changed"], 1)
            self.assertEqual(analysis["counts"]["backup_missing"], 0)
            self.assertFalse(
                any(r.get("code") == "backup_missing" for r in analysis["risks"])
            )
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
            self.assertIn("配置变更", analysis["backup_summary"])

    def test_skips_empty_newer_previous_and_uses_older(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-05"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            _write_cfg(root, "2026-04-01", "acc-01", "hostname ACC-SW-1\n")
            empty = root / "backups" / "2026-04-03" / "acc-01.cfg"
            empty.parent.mkdir(parents=True, exist_ok=True)
            empty.write_text("", encoding="utf-8")
            _write_cfg(root, "2026-04-05", "acc-01", "hostname ACC-SW-1\n")
            analysis = analyze_day(load_day(date(2026, 4, 5), root=root))
            row = analysis["inspected"][0]
            self.assertEqual(row["backup_status"], "unchanged")
            self.assertEqual(row["backup_previous_date"], "2026-04-01")

    def test_timestamp_only_is_unchanged(self) -> None:
        prev = (
            "! Last configuration change at 2026-03-28 02:30:11 CST Tue Mar 28 2026\n"
            "sysname ACC-SW-1\n"
            "clock datetime 02:30:11 2026-03-28\n"
            "mac-address 00:11:22:33:44:55\n"
            "interface GigabitEthernet0/0/1\n"
        )
        today = (
            "! Last configuration change at 2026-04-02 03:30:22 CST Thu Apr 2 2026\n"
            "sysname ACC-SW-1\n"
            "clock datetime 03:30:22 2026-04-02\n"
            "mac-address 00:11:22:33:44:55\n"
            "interface GigabitEthernet0/0/1\n"
        )
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "unchanged")
        self.assertEqual(row["backup_change_summary"], "")
        self.assertEqual(analysis["counts"]["backup_changed"], 0)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_bang_and_blank_only_is_unchanged(self) -> None:
        prev = "!\n\nsysname ACC-SW-1\n!\ninterface GigabitEthernet0/0/1\n"
        today = "sysname ACC-SW-1\n\n\n!\n!\ninterface GigabitEthernet0/0/1\n!\n"
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "unchanged")
        self.assertEqual(row["backup_change_summary"], "")
        self.assertEqual(analysis["counts"]["backup_changed"], 0)

    def test_adx_cipher_reencode_is_unchanged(self) -> None:
        prev = (
            "hostname ADX-01\n"
            "!\n"
            "header login information %^%\n"
            "user admin\n"
            " password encrypted OldBlobAAA111BBB222CCC333DDD\n"
            "snmp-server community cipher %^%#oldwrapXYZ%^%#\n"
            " password 7 abcdef0123456789abcdef\n"
            "local-user ops password cipher $c$3$OldHashValue000111222\n"
        )
        today = (
            "hostname ADX-01\n"
            "!\n"
            "header login information %^%\n"
            "user admin\n"
            " password encrypted NewBlobZZZ999YYY888XXX777WWW\n"
            "snmp-server community cipher %^%#newwrapUVW%^%#\n"
            " password 7 fedcba9876543210fedcba\n"
            "local-user ops password cipher $c$3$NewHashValue999888777\n"
        )
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "unchanged")
        self.assertEqual(row["backup_change_summary"], "")
        self.assertEqual(analysis["counts"]["backup_changed"], 0)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_real_command_add_remove_is_changed(self) -> None:
        prev = "sysname ACC-SW-1\ninterface GigabitEthernet0/0/1\nacl 2000\n"
        today = "sysname ACC-SW-1\ninterface GigabitEthernet0/0/1\nacl 3000\n"
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "changed")
        summary = row["backup_change_summary"]
        self.assertIn("+1/-1", summary)
        self.assertLessEqual(len(summary), 80)
        self.assertNotIn("@@", summary)
        dumped = json.dumps(analysis, ensure_ascii=False)
        self.assertNotIn("diff --git", dumped)
        self.assertEqual(analysis["counts"]["backup_changed"], 1)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_html_missing_label(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
            )
            day_dir = root / "data" / "2026-04-02"
            _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
            html = generate_daily_report(date(2026, 4, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            self.assertIn("缺当日", html)


class TestDayTrends(unittest.TestCase):
    def _day_with_cpu(
        self,
        root: Path,
        day: str,
        *,
        cpu: float,
        extra_alarm: str | None = None,
    ) -> None:
        _write_json(
            root / "docs" / "device-inventory.json",
            [_inventory_row("acc-01", "ACC-SW-1", "10.0.0.2")],
        )
        day_dir = root / "data" / day
        _write_json(day_dir / "acc-01" / "identity.json", {"hostname": "ACC-SW-1"})
        _write_json(
            day_dir / "acc-01" / "resources.json",
            {
                "cpu": {"system_cpu_usage_percent": cpu},
                "memory": {"memory_using_percent": 40.0},
            },
        )
        _write_json(day_dir / "acc-01" / "config_backup.json", {"collected": True})
        if extra_alarm:
            _write_json(
                day_dir / "acc-01" / "alarms.json",
                {"active_count": 1, "active_sample": [extra_alarm]},
            )

    def test_no_yesterday_skips_trend_and_still_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._day_with_cpu(root, "2026-07-02", cpu=91.0)
            outputs = generate_daily_report(date(2026, 7, 2), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            self.assertFalse(analysis["trend"]["available"])
            self.assertEqual(analysis["trend"]["previous_date"], "2026-07-01")
            self.assertEqual(analysis["trend"]["counts"]["new"], 0)
            self.assertNotIn("trend", analysis["risks"][0])
            self.assertIn("不做趋势对比", html)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 5)
            self.assertTrue(outputs.analysis.is_file())

    def test_corrupt_yesterday_does_not_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._day_with_cpu(root, "2026-07-02", cpu=91.0)
            bad = root / "reports" / "2026-07-01" / "analysis.json"
            bad.parent.mkdir(parents=True, exist_ok=True)
            bad.write_text("{not-json", encoding="utf-8")
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            self.assertFalse(analysis["trend"]["available"])
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 5)

    def test_new_continuing_resolved_and_port_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._day_with_cpu(
                root,
                "2026-07-02",
                cpu=91.0,
                extra_alarm="Interface GigabitEthernet0/0/2 has turned into DOWN state.",
            )
            _write_json(
                root / "reports" / "2026-07-01" / "analysis.json",
                {
                    "date": "2026-07-01",
                    "risks": [
                        {
                            "device_id": "acc-01",
                            "hostname": "ACC-SW-1",
                            "management_ip": "10.0.0.2",
                            "code": "cpu_critical",
                            "severity": "P2",
                            "problem": "CPU 使用率 90%",
                            "consecutive_days": 2,
                        },
                        {
                            "device_id": "acc-01",
                            "hostname": "ACC-SW-1",
                            "management_ip": "10.0.0.2",
                            "code": "alarm_port_down",
                            "severity": "P2",
                            "problem": "端口 Down，GigabitEthernet0/0/1",
                            "port": "GigabitEthernet0/0/1",
                            "ports": ["GigabitEthernet0/0/1"],
                        },
                        {
                            "device_id": "acc-01",
                            "hostname": "ACC-SW-1",
                            "management_ip": "10.0.0.2",
                            "code": "ntp_unsync",
                            "severity": "P3",
                            "problem": "NTP 未同步",
                        },
                    ],
                    "inspected": [
                        {
                            "device_id": "acc-01",
                            "hostname": "ACC-SW-1",
                            "cpu_percent": 80.0,
                            "memory_percent": 42.0,
                        }
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            html = generate_daily_report(date(2026, 7, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            self.assertTrue(analysis["trend"]["available"])
            new_codes = {(r["code"], r.get("port")) for r in analysis["trend"]["new"]}
            cont_codes = {
                (r["code"], r.get("port")) for r in analysis["trend"]["continuing"]
            }
            gone_codes = {
                (r["code"], r.get("port")) for r in analysis["trend"]["resolved"]
            }
            self.assertIn(("alarm_port_down", "GigabitEthernet0/0/2"), new_codes)
            self.assertIn(("cpu_critical", None), cont_codes)
            self.assertIn(("ntp_unsync", None), gone_codes)
            self.assertIn(("alarm_port_down", "GigabitEthernet0/0/1"), gone_codes)
            cpu_risk = next(r for r in analysis["risks"] if r["code"] == "cpu_critical")
            self.assertEqual(cpu_risk["trend"], "continuing")
            self.assertEqual(cpu_risk["consecutive_days"], 3)
            self.assertEqual(cpu_risk["trend_label"], "历史未恢复")
            self.assertEqual(cpu_risk["age_label"], "连续 3 天")
            self.assertEqual(cpu_risk["deduction"], 5)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 8)
            self.assertIn("新增", html)
            self.assertIn("历史未恢复", html)
            self.assertIn("连续 3 天", html)
            self.assertIn("今日消失", html)

    def test_resource_up_and_down(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._day_with_cpu(root, "2026-07-02", cpu=85.0)
            _write_json(
                root / "reports" / "2026-07-01" / "analysis.json",
                {
                    "date": "2026-07-01",
                    "risks": [],
                    "inspected": [
                        {
                            "device_id": "acc-01",
                            "cpu_percent": 80.0,
                            "memory_percent": 50.0,
                        }
                    ],
                },
            )
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            roster = analysis["inspected"][0]
            self.assertEqual(roster["cpu_percent"], 85.0)
            self.assertEqual(roster["cpu_delta"], 5.0)
            self.assertEqual(roster["memory_percent"], 40.0)
            self.assertEqual(roster["memory_delta"], -10.0)
            res = analysis["trend"]["resources"][0]
            self.assertEqual(res["cpu_delta"], 5.0)
            self.assertEqual(res["memory_delta"], -10.0)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 2)

    def test_resource_fallback_top_cpu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._day_with_cpu(root, "2026-07-02", cpu=70.0)
            _write_json(
                root / "reports" / "2026-07-01" / "analysis.json",
                {
                    "date": "2026-07-01",
                    "risks": [],
                    "inspected": [{"device_id": "acc-01"}],
                    "top_cpu": [{"device_id": "acc-01", "value": 72.0}],
                    "top_memory": [{"device_id": "acc-01", "value": 41.0}],
                },
            )
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            self.assertEqual(analysis["inspected"][0]["cpu_delta"], -2.0)
            self.assertEqual(analysis["inspected"][0]["memory_delta"], -1.0)


_CHASSIS_ALARM_2022 = (
    "1/Independent/2022-06-01 19:59:25+08:00/-/0xffdc2002/"
    "hwChassisFail/Critical/Start/ OID 1.3.6.1.4.1.2011.5.25.219.2.1.3 "
    'The chassis partially failed. (EntPhysicalName="CHASSIS 1")'
)


class TestRiskAge(unittest.TestCase):
    def _write_core(self, root: Path, day: str, *, ntp_sync: bool | None) -> None:
        _write_json(
            root / "docs" / "device-inventory.json",
            [
                _inventory_row(
                    "core-01",
                    "CORE-SW-1",
                    "10.0.0.1",
                    role="core",
                    tags=["critical"],
                )
            ],
        )
        day_dir = root / "data" / day / "core-01"
        _write_json(day_dir / "identity.json", {"hostname": "CORE-SW-1"})
        _write_json(day_dir / "config_backup.json", {"collected": True})
        _write_json(
            day_dir / "alarms.json",
            {"active_count": 1, "active_sample": [_CHASSIS_ALARM_2022]},
        )
        if ntp_sync is not None:
            _write_json(
                day_dir / "clock.json",
                {"ntp_synchronized": ntp_sync, "ntp_detail": "clock status: unsynchronized"},
            )

    def _yesterday_chassis(self, root: Path, *, consecutive_days: int) -> None:
        _write_json(
            root / "reports" / "2026-07-01" / "analysis.json",
            {
                "date": "2026-07-01",
                "risks": [
                    {
                        "device_id": "core-01",
                        "hostname": "CORE-SW-1",
                        "management_ip": "10.0.0.1",
                        "code": "alarm_chassis_fail",
                        "severity": "P1",
                        "problem": "机框部分故障",
                        "consecutive_days": consecutive_days,
                    }
                ],
                "inspected": [{"device_id": "core-01", "hostname": "CORE-SW-1"}],
            },
        )

    def test_parse_device_recorded_time_formats(self) -> None:
        self.assertEqual(
            parse_device_recorded_time(_CHASSIS_ALARM_2022),
            "2022-06-01 19:59:25+08:00",
        )
        self.assertEqual(
            parse_device_recorded_time("#Aug 14 2023 10:22:33+08:00 chassis fail"),
            "2023-08-14 10:22:33+08:00",
        )
        self.assertEqual(
            parse_device_recorded_time("%Aug 14 08:43:20:084 2023 hostname MSG"),
            "2023-08-14 08:43:20+08:00",
        )
        self.assertEqual(
            parse_device_recorded_time("event 2022/03/15 11:22:33 chassis"),
            "2022-03-15 11:22:33+08:00",
        )
        self.assertIsNone(parse_device_recorded_time("no timestamp here"))

    def test_new_alarm_labeled_new(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_core(root, "2026-07-02", ntp_sync=True)
            _write_json(
                root / "reports" / "2026-07-01" / "analysis.json",
                {
                    "date": "2026-07-01",
                    "risks": [],
                    "inspected": [{"device_id": "core-01"}],
                },
            )
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            html = generate_daily_report(date(2026, 7, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            chassis = next(r for r in analysis["risks"] if r["code"] == "alarm_chassis_fail")
            self.assertEqual(chassis["trend"], "new")
            self.assertEqual(chassis["trend_label"], "新增")
            self.assertEqual(chassis["consecutive_days"], 1)
            self.assertNotIn("first_seen", chassis)
            self.assertIn("新增", html)
            self.assertEqual(chassis["deduction"], 8)

    def test_continuing_n_days_historical_unresolved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_core(root, "2026-07-02", ntp_sync=True)
            self._yesterday_chassis(root, consecutive_days=4)
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            html = generate_daily_report(date(2026, 7, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            chassis = next(r for r in analysis["risks"] if r["code"] == "alarm_chassis_fail")
            self.assertEqual(chassis["trend"], "continuing")
            self.assertEqual(chassis["trend_label"], "历史未恢复")
            self.assertEqual(chassis["consecutive_days"], 5)
            self.assertEqual(chassis["age_label"], "连续 5 天")
            self.assertNotIn("first_seen", chassis)
            self.assertEqual(chassis["deduction"], 8)
            self.assertIn("历史未恢复", html)
            self.assertIn("连续 5 天", html)

    def test_ntp_unsync_does_not_trust_device_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_core(root, "2026-07-02", ntp_sync=False)
            self._yesterday_chassis(root, consecutive_days=2)
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            html = generate_daily_report(date(2026, 7, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            chassis = next(r for r in analysis["risks"] if r["code"] == "alarm_chassis_fail")
            ntp = next(r for r in analysis["risks"] if r["code"] == "ntp_unsync")
            self.assertEqual(chassis["consecutive_days"], 3)
            self.assertEqual(chassis["trend"], "continuing")
            self.assertNotIn("device_recorded_time", chassis)
            self.assertNotIn("first_seen", chassis)
            self.assertTrue(chassis["clock_unreliable"])
            self.assertIn("时钟不可靠", chassis["clock_note"])
            self.assertTrue(ntp["clock_unreliable"])
            self.assertEqual(chassis["deduction"], 8)
            self.assertEqual(ntp["deduction"], 2)
            self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 10)
            self.assertIn("时钟不可靠", html)
            self.assertNotIn("设备记录时间 2022-06-01", html)

    def test_reliable_clock_still_shows_device_time(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._write_core(root, "2026-07-02", ntp_sync=True)
            self._yesterday_chassis(root, consecutive_days=1)
            analysis = analyze_day(load_day(date(2026, 7, 2), root=root))
            html = generate_daily_report(date(2026, 7, 2), root=root).html.read_text(
                encoding="utf-8"
            )
            chassis = next(r for r in analysis["risks"] if r["code"] == "alarm_chassis_fail")
            self.assertEqual(chassis["consecutive_days"], 2)
            self.assertEqual(chassis["device_recorded_time"], "2022-06-01 19:59:25+08:00")
            self.assertFalse(chassis["clock_unreliable"])
            self.assertNotIn("first_seen", chassis)
            line = next(
                r for r in analysis["alarm_lines"] if r["code"] == "alarm_chassis_fail"
            )
            self.assertEqual(line["device_recorded_time"], "2022-06-01 19:59:25+08:00")
            self.assertIn("设备记录时间 2022-06-01 19:59:25+08:00", html)
            self.assertNotIn("时钟不可靠（NTP 未对齐，不采信设备时间）", html)


def _scaled_day(root: Path, copies: int, day: str = "2026-03-01") -> None:
    """``copies`` × (one clean access switch + one at CPU 91% → P2)."""
    inventory = []
    devices = []
    day_dir = root / "data" / day
    for i in range(copies):
        for kind, cpu in (("ok", 12.0), ("cpu", 91.0)):
            dev_id = f"acc-{kind}-{i:02d}"
            host = f"ACC-{kind.upper()}-{i:02d}"
            inventory.append(_inventory_row(dev_id, host, f"10.1.{i}.{1 if kind == 'ok' else 2}"))
            devices.append(
                {"device_id": dev_id, "hostname": host, "vendor": "Huawei", "status": "ok", "message": "OK"}
            )
            _write_json(day_dir / dev_id / "identity.json", {"hostname": host})
            _write_json(
                day_dir / dev_id / "resources.json",
                {"cpu": {"system_cpu_usage_percent": cpu}, "memory": {"memory_using_percent": 12.0}},
            )
            _write_json(day_dir / dev_id / "config_backup.json", {"collected": True})
    _write_json(root / "docs" / "device-inventory.json", inventory)
    n = len(devices)
    _write_json(
        day_dir / "summary_basic.json",
        {
            "profile": "basic",
            "eligible_count": n,
            "succeeded_count": n,
            "failed_count": 0,
            "skipped_count": 0,
            "started_at": f"{day} 02:30:00",
            "finished_at": f"{day} 02:31:00",
            "devices": devices,
        },
    )


class TestHealthyDeviceRate(unittest.TestCase):
    """LAN-159: fleet metric is healthy devices / inspected, not 100 − Σ deductions."""

    def test_device_score_and_rate_helpers(self) -> None:
        from aion.health import device_score, fleet_health, healthy_rate

        self.assertEqual(device_score([{"severity": "P2", "deduction": 5}]), 95)
        self.assertEqual(device_score([{"severity": "P2"}]), 100)
        self.assertEqual(device_score([{"deduction": 60}, {"deduction": 60}]), 0)
        self.assertEqual(healthy_rate(15, 22), 68)
        self.assertEqual(healthy_rate(199, 200), 99)
        self.assertIsNone(healthy_rate(0, 0))
        self.assertEqual(
            fleet_health(
                ["a", "b", "c"],
                [
                    {"device_id": "a", "severity": "P1"},
                    {"device_id": "b", "severity": "P3"},
                ],
            ),
            (2, 66),
        )

    def test_mini_day_counts_p3_only_device_as_healthy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _mini_day(root, "2026-02-01")
            outputs = generate_daily_report(date(2026, 2, 1), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            md = outputs.markdown.read_text(encoding="utf-8") if outputs.markdown else ""
            self.assertNotIn("health_score", analysis)
            self.assertEqual(analysis["inspected_count"], 3)
            self.assertEqual(analysis["healthy_devices"], 1)
            self.assertEqual(analysis["healthy_rate"], 33)
            rows = {r["device_id"]: r for r in analysis["inspected"]}
            for dev_id, row in rows.items():
                own = sum(r["deduction"] for r in analysis["risks"] if r["device_id"] == dev_id)
                self.assertEqual(row["device_score"], max(0, 100 - own))
            self.assertEqual(rows["acc-02"]["device_score"], 100 - 2)
            self.assertIn("健康设备率", html)
            self.assertIn("33%", html)
            self.assertIn("1/3 台无 P0–P2 风险", html)
            self.assertIn("<th>设备分</th>", html)
            self.assertNotIn("健康分", html)
            self.assertIn("健康设备率：33%", md)

    def test_empty_day_rate_is_null(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "2026-01-02").mkdir(parents=True)
            outputs = generate_daily_report(date(2026, 1, 2), root=root)
            analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))
            html = outputs.html.read_text(encoding="utf-8")
            self.assertEqual(analysis["healthy_devices"], 0)
            self.assertIsNone(analysis["healthy_rate"])
            self.assertIn("当日无已巡检设备", html)

    def test_doubling_fleet_does_not_lower_rate(self) -> None:
        results = []
        for copies in (2, 4):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _scaled_day(root, copies)
                analysis = analyze_day(
                    load_day(date(2026, 3, 1), root=root),
                    generated_at=datetime(2026, 3, 1, 4, 0, 0),
                )
                results.append(analysis)
        small, large = results
        self.assertEqual(large["inspected_count"], 2 * small["inspected_count"])
        # Deductions double with the fleet; the old 100 − Σ metric would fall.
        self.assertEqual(
            sum(r["deduction"] for r in large["risks"]),
            2 * sum(r["deduction"] for r in small["risks"]),
        )
        self.assertEqual(small["healthy_rate"], 50)
        self.assertEqual(large["healthy_rate"], small["healthy_rate"])
        self.assertEqual(large["healthy_devices"], 2 * small["healthy_devices"])

    def test_fuxiao_brief_branding_and_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _mini_day(root, "2026-02-01")
            outputs = generate_daily_report(
                date(2026, 2, 1),
                root=root,
                generated_at=datetime(2026, 2, 1, 4, 0, 0),
            )
            self.assertEqual(outputs.html.name, "daily_inspection.html")
            self.assertEqual(outputs.analysis.name, "analysis.json")
            assert outputs.markdown is not None
            self.assertEqual(outputs.markdown.name, "daily_inspection.md")

            html = outputs.html.read_text(encoding="utf-8")
            md = outputs.markdown.read_text(encoding="utf-8")

            self.assertIn("<title>拂晓简报 · 2026-02-01</title>", html)
            self.assertIn("<h1>拂晓简报</h1>", html)
            self.assertIn("夜巡 · 只读巡检 · 未调用模型", html)
            self.assertIn("M14 41A18 18 0 0 1 50 41Z", html)
            self.assertNotIn("<script", html.lower())
            self.assertNotIn("每日巡检报告", html)
            self.assertNotIn("每日网络巡检报告", html)
            self.assertIn("© 青岛市教育装备与信息技术中心", html)

            sign_lines = [line for line in html.splitlines() if "NIGHTWATCH" in line]
            self.assertEqual(len(sign_lines), 1)
            self.assertIn("夜巡", sign_lines[0])
            self.assertNotIn("©", sign_lines[0])
            self.assertNotIn("&copy;", sign_lines[0].lower())

            self.assertTrue(md.startswith("# 拂晓简报（调试） 2026-02-01\n"))


if __name__ == "__main__":
    unittest.main()

