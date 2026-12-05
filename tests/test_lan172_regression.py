"""LAN-172 regression tests: analysis-side fixes from the post-rebuild deep review.

Port Down event counting, per-port consecutive days, alarm level words, and a
malformed yesterday ``analysis.json``.
"""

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

from aion.analysis.alarm_text import collapse_port_repeats, parse_alarm_line  # noqa: E402
from aion.analysis.day_trends import apply_day_trends  # noqa: E402
from aion.paths import daily_analysis_file  # noqa: E402

FIXTURES = _ROOT / "tests" / "fixtures"
DAY = date(2026, 9, 15)
YESTERDAY = date(2026, 9, 14)


class TestPortDownEventCount(unittest.TestCase):
    def test_s5720_counts_events_not_log_lines(self) -> None:
        """Huawei writes IF_STATE + PORTDOWNINFO in the same second for one Down."""
        lines = (FIXTURES / "huawei_s5720_standard" / "logbuffer.txt").read_text(encoding="utf-8").splitlines()
        findings = [f for f in (parse_alarm_line(line) for line in lines) if f and f.kind == "port_down"]
        counts = {f.entity: f.repeat_count for f in collapse_port_repeats(findings)}
        self.assertEqual(counts["GigabitEthernet0/0/33"], 2)
        self.assertEqual(counts["GigabitEthernet0/0/23"], 1)
        self.assertEqual(counts["GigabitEthernet0/0/29"], 4)

    def test_lines_without_timestamp_still_count_each(self) -> None:
        line = "Interface GigabitEthernet0/0/1 has turned into DOWN state."
        findings = [f for f in (parse_alarm_line(line), parse_alarm_line(line)) if f]
        self.assertEqual(collapse_port_repeats(findings)[0].repeat_count, 2)


class TestAlarmLevelWords(unittest.TestCase):
    def test_h3c_emergency_and_alert_score_as_critical(self) -> None:
        for word in ("EMERGENCY", "ALERT"):
            finding = parse_alarm_line(f"1   {word}   Board 2 lost heartbeat")
            assert finding is not None
            self.assertEqual(finding.native_level, word)
            self.assertEqual((finding.severity, finding.deduction), ("P1", 6))

    def test_huawei_minor_is_its_own_level_not_the_description_word(self) -> None:
        finding = parse_alarm_line("0x81  Minor  2026-09-14 12:00:00  The link error rate is high")
        assert finding is not None
        self.assertEqual(finding.native_level, "MINOR")
        self.assertEqual((finding.severity, finding.deduction), ("P3", 1))

    def test_ospf_interface_up_states_are_recovery_down_stays_p2(self) -> None:
        head = "Dec  5 2026 03:10:00+08:00 SW %%01OSPF/3/ospfIfStateChange: The status of the non-virtual interface changes. "
        for state in ("4", "5", "6", "7", "DR", "BDR", "DROther", "PointToPoint"):
            self.assertIsNone(parse_alarm_line(head + f"(RouterId=1.1.1.1, IfState={state}, IfName=Vlanif10)"), state)
        for state in ("1", "Down", "3"):
            finding = parse_alarm_line(head + f"(RouterId=1.1.1.1, IfState={state}, IfName=Vlanif10)")
            assert finding is not None, state
            self.assertEqual((finding.kind, finding.severity, finding.deduction), ("ospf_if_change", "P2", 3))

    def test_prose_alert_is_not_a_level(self) -> None:
        finding = parse_alarm_line("Temperature alert raised for card 3")
        assert finding is not None
        self.assertEqual(finding.native_level, "UNKNOWN")


def _port_risk(ports: list[str], **extra: object) -> dict[str, object]:
    return {
        "device_id": "dev-01",
        "hostname": "SW-01",
        "code": "alarm_port_down",
        "severity": "P2",
        "problem": "端口近期 Down",
        "ports": ports,
        **extra,
    }


def _write_yesterday(root: Path, payload: object) -> None:
    path = daily_analysis_file(YESTERDAY, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class TestPerPortConsecutiveDays(unittest.TestCase):
    def test_new_port_in_an_old_group_starts_at_its_own_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_yesterday(
                root,
                {
                    "date": YESTERDAY.isoformat(),
                    "risks": [
                        _port_risk(
                            ["GE0/0/1", "GE0/0/2"],
                            consecutive_days=5,
                            port_consecutive_days={"ge0/0/1": 5, "ge0/0/2": 1},
                        )
                    ],
                },
            )
            analysis: dict[str, Any] = {"risks": [_port_risk(["GE0/0/1", "GE0/0/2", "GE0/0/3"])]}
            apply_day_trends(analysis, day=DAY, root=root)
            row: dict[str, Any] = analysis["risks"][0]
            per_port = row["port_consecutive_days"]
            keys = sorted(per_port)
            self.assertEqual([per_port[k] for k in keys], [6, 2, 1])
            self.assertEqual(row["consecutive_days"], 6)
            days = sorted(int(item["consecutive_days"]) for item in analysis["trend"]["continuing"])
            self.assertEqual(days, [2, 6])

    def test_old_files_without_per_port_counts_keep_the_group_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_yesterday(root, {"risks": [_port_risk(["GE0/0/1"], consecutive_days=3)]})
            analysis = {"risks": [_port_risk(["GE0/0/1"])]}
            apply_day_trends(analysis, day=DAY, root=root)
            self.assertEqual(analysis["risks"][0]["consecutive_days"], 4)


class TestMalformedYesterday(unittest.TestCase):
    def test_wrong_field_types_do_not_crash_the_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_yesterday(root, {"risks": 5, "inspected": "x", "top_cpu": 3, "top_memory": {"a": 1}})
            analysis = {
                "risks": [_port_risk(["GE0/0/1"])],
                "inspected": [{"device_id": "dev-01", "cpu_percent": 10}],
            }
            apply_day_trends(analysis, day=DAY, root=root)
            self.assertTrue(analysis["trend"]["available"])
            self.assertEqual(analysis["trend"]["counts"]["new"], 1)

    def test_non_utf8_yesterday_is_treated_as_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = daily_analysis_file(YESTERDAY, root)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\xff\xfe{}")
            analysis: dict[str, object] = {"risks": []}
            apply_day_trends(analysis, day=DAY, root=root)
            self.assertFalse(analysis["trend"]["available"])  # type: ignore[index]


class TestRegistrationXlsxText(unittest.TestCase):
    def test_control_chars_and_leading_equals_are_written_as_text(self) -> None:
        from dataclasses import fields
        from datetime import datetime

        from openpyxl import load_workbook

        from aion.registration.assemble import RegistrationRow
        from aion.registration.xlsx import write_registration_xlsx

        names = [f.name for f in fields(RegistrationRow) if f.type in ("str", str) and f.name not in ("cpu_flag", "mem_flag")]
        values_in = {name: "x" for name in names}
        values_in["hostname"] = "=HYPERLINK(\"http://x\")"
        values_in["model"] = "S5720\x01\x04-52X"
        row = RegistrationRow(**values_in)  # type: ignore[arg-type]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "registration.xlsx"
            write_registration_xlsx(path, [row], day=DAY, generated_at=datetime(2026, 9, 15, 4, 15))
            ws = load_workbook(path).worksheets[0]
            values = [ws.cell(5, col).value for col in range(1, 8)]
            self.assertIn("=HYPERLINK(\"http://x\")", values)
            self.assertEqual(ws.cell(5, values.index("=HYPERLINK(\"http://x\")") + 1).data_type, "s")
            self.assertIn("S5720-52X", values)


class TestThresholdsFinite(unittest.TestCase):
    def test_nan_and_inf_are_rejected(self) -> None:
        from aion.config import ConfigError
        from aion.thresholds import get_thresholds

        for raw in ("nan", "inf", float("nan"), float("inf")):
            with self.subTest(raw=raw):
                with self.assertRaises(ConfigError):
                    get_thresholds({"thresholds": {"cpu_p2_percent": raw}}, source="test")


class TestInventoryValidation(unittest.TestCase):
    def _load(self, rows: list[dict[str, Any]]) -> None:
        from aion.inventory import load_inventory

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inv.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            load_inventory(path)

    def test_padded_case_duplicate_and_string_enabled_are_rejected(self) -> None:
        from aion.inventory import InventoryError

        cases: list[list[dict[str, Any]]] = [
            [{"id": " dev-01"}],
            [{"id": 7}],
            [{"id": "dev-01"}, {"id": "DEV-01"}],
            [{"id": "dev-01", "enabled": "false"}],
        ]
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(InventoryError):
                self._load(rows)

    def test_clean_rows_pass(self) -> None:
        self._load([{"id": "dev-01", "enabled": False}, {"id": "dev-02"}])


class TestSettingsValidation(unittest.TestCase):
    def _load(self, text: str) -> dict[str, object]:
        from aion.config import load_settings

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.yaml"
            path.write_text(text, encoding="utf-8")
            return load_settings(path)

    def test_section_with_all_children_commented_keeps_defaults(self) -> None:
        settings = self._load("ssh:\n  # command_timeout: 60\npaths:\n")
        ssh = settings["ssh"]
        assert isinstance(ssh, dict)
        self.assertEqual(ssh["command_timeout"], 60)
        self.assertIsInstance(settings["paths"], dict)

    def test_zero_or_negative_numbers_are_rejected(self) -> None:
        from aion.config import ConfigError

        for text in ("ssh:\n  command_timeout: 0\n", "ssh:\n  connect_timeout: -5\n", "ssh:\n  max_retries: -1\n"):
            with self.subTest(text=text), self.assertRaises(ConfigError):
                self._load(text)

    def test_relative_known_hosts_resolves_against_the_program_root(self) -> None:
        from aion.config import PROJECT_ROOT, known_hosts_path

        self.assertEqual(known_hosts_path({"ssh": {"known_hosts": "config/kh"}}), PROJECT_ROOT / "config" / "kh")


class TestSplitDataRootInventory(unittest.TestCase):
    def test_report_on_a_split_data_root_uses_the_program_inventory(self) -> None:
        """LAN-172: --root without docs/ read no inventory and every device fell out of it."""
        from unittest.mock import patch

        sys.path.insert(0, str(_ROOT / "tests"))
        from test_cockpit_api import _normal_day  # noqa: E402

        from aion.report.cli import generate_daily_report

        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "program"
            data = Path(tmp) / "data-root"
            _normal_day(data)
            (program / "docs").mkdir(parents=True)
            (data / "docs" / "device-inventory.json").replace(program / "docs" / "device-inventory.json")
            with patch("aion.report.cli.PROJECT_ROOT", program):
                generate_daily_report(DAY, root=data, write_markdown=False, settings={})
            analysis = json.loads(daily_analysis_file(DAY, data).read_text(encoding="utf-8"))
            hosts = {row.get("hostname") for row in analysis.get("inspected") or []}
            self.assertIn("CORE-SW", hosts)


class TestRecoveryProbeConfig(unittest.TestCase):
    def _rules(self, text: str):  # type: ignore[no-untyped-def]
        from aion.recovery.probe import load_rules

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.yaml"
            path.write_text(text, encoding="utf-8")
            return load_rules(path)

    def test_nan_timeout_and_overlong_host_fail_closed(self) -> None:
        from aion.recovery.probe import evaluate, tcp_probe

        nan = self._rules("approved: true\ntimeout_seconds: .nan\ntargets:\n  - host: a.invalid\n    port: 9\n")
        self.assertEqual(nan.error, "timeout_seconds")
        long_host = self._rules(f"approved: true\ntargets:\n  - host: {'a' * 300}\n    port: 9\n")
        self.assertEqual(long_host.error, "target_host")
        label = self._rules(f"approved: true\ntargets:\n  - host: {'a' * 64}.invalid\n    port: 9\n")
        self.assertEqual(label.error, "")
        result = evaluate(label, tcp_probe)
        self.assertFalse(result.ok)


class TestH3cLegacyMemoryTable(unittest.TestCase):
    def test_used_ratio_above_half_is_not_inverted(self) -> None:
        from aion.parsers.h3c_basic import _parse_memory  # pyright: ignore[reportPrivateUsage]

        busy = "Slot CPU Total Used Free UsedRatio\n 1   0   1000  800  200  80.0%\n"
        self.assertEqual(_parse_memory(busy)["memory_using_percent"], 80.0)
        free = "Slot CPU Total Used Free FreeRatio\n 1   0   1000  300  700  70.0%\n"
        self.assertEqual(_parse_memory(free)["memory_using_percent"], 30.0)


if __name__ == "__main__":
    unittest.main()
