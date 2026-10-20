"""LAN-147: H3C standard environment layouts that parsed as zero rows.

Covers sanitized shapes for the S9810 power table, fan-tray block, and
chassis temperature columns; the S5120-EI four-column temperature table;
the S5120-SI hotspot row under a Slot header; and the S5130S PowerID
table with a Mode column. No command-table, threshold, or deduction change.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.load_day import collect_parse_warnings  # noqa: E402
from aion.parsers.h3c_standard import parse_h3c_standard  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_DAY = date(2026, 10, 20)
_FAULT_TOKENS = ("fault", "fail", "abnormal", "error")


def _read(folder: str, name: str) -> str:
    return (_FIXTURES / folder / name).read_text(encoding="utf-8")


def _env(outputs: dict[str, str]) -> dict:
    return parse_h3c_standard(outputs)["environment"]


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _analyze(root: Path) -> dict:
    snapshot = load_day(_DAY, root=root)
    analysis = analyze_day(snapshot)
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    return analysis


def _root_with(
    device_id: str,
    environment: dict,
    alarms: dict | None = None,
) -> Path:
    root = Path(tempfile.mkdtemp())
    _write_json(
        root / "docs" / "device-inventory.json",
        [
            {
                "id": device_id,
                "hostname": f"HOST-{device_id}",
                "management_ip": "10.0.0.1",
                "vendor": "H3C",
                "device_type": "switch",
                "role": "access",
                "enabled": True,
            }
        ],
    )
    day = root / "data" / _DAY.isoformat() / device_id
    _write_json(day / "environment.json", environment)
    _write_json(day / "config_backup.json", {"collected": True})
    if alarms is not None:
        _write_json(day / "alarms.json", alarms)
    return root


def _risks(analysis: dict, device_id: str) -> list[dict]:
    return [row for row in analysis["risks"] if row["device_id"] == device_id]


def _warnings(analysis: dict, device_id: str) -> list[dict]:
    return [
        row
        for row in analysis.get("parse_warnings") or []
        if row.get("device_id") == device_id
    ]


class TestS9810PowerTable(unittest.TestCase):
    def test_chassis_and_powerid_kept_on_fault(self) -> None:
        power = _env({"power": _read("h3c_s9810_standard", "power.txt")})["power"]
        self.assertEqual(power["source"], "power")
        self.assertEqual(power["count"], 4)
        self.assertEqual(power["present"], 4)
        self.assertEqual(power["supplying"], 3)
        by_key = {(item["chassis"], item["id"]): item for item in power["items"]}
        fault = by_key[(2, "PWR4")]
        self.assertEqual(fault["state"], "Fault")
        self.assertEqual(fault["mode"], None)
        self.assertEqual(fault["online"], "Present")
        self.assertEqual(by_key[(1, "PWR1")]["state"], "Normal")
        self.assertEqual(by_key[(2, "PWR1")]["state"], "Normal")

    def test_fault_without_alarm_is_existing_env_power_fault(self) -> None:
        environment = _env({"power": _read("h3c_s9810_standard", "power.txt")})
        analysis = _analyze(_root_with("lab-s9810", environment))
        risks = _risks(analysis, "lab-s9810")
        self.assertEqual([row["code"] for row in risks], ["env_power_fault"])
        self.assertEqual(risks[0]["severity"], "P1")
        self.assertEqual(risks[0]["deduction"], 8)
        self.assertIn("2/PWR4", risks[0]["problem"])
        self.assertNotIn("PWR1", risks[0]["problem"])

    def test_alarm_power_fault_is_not_cancelled(self) -> None:
        environment = _env({"power": _read("h3c_s9810_standard", "power.txt")})
        analysis = _analyze(
            _root_with(
                "lab-s9810",
                environment,
                alarms={
                    "active_count": 1,
                    "active_sample": ["Chassis 2 power 4 is faulty."],
                    "recent_log_sample": [],
                },
            )
        )
        codes = [row["code"] for row in _risks(analysis, "lab-s9810")]
        self.assertIn("alarm_power_fault", codes)
        self.assertNotIn("env_power_fault", codes)
        self.assertEqual(
            [row["deduction"] for row in _risks(analysis, "lab-s9810")],
            [8],
        )


class TestS9810FanTray(unittest.TestCase):
    def test_normal_trays_and_speed_rows_are_not_faults(self) -> None:
        fans = _env({"fan": _read("h3c_s9810_standard", "fan.txt")})["fans"]
        self.assertEqual(fans["source"], "fan")
        self.assertEqual(fans["count"], 7)
        self.assertEqual(fans["present"], 7)
        states = [str(item["state"]) for item in fans["items"]]
        self.assertTrue(states)
        self.assertTrue(all(state.lower() == "normal" for state in states))
        self.assertFalse(
            any(token in state.lower() for state in states for token in _FAULT_TOKENS)
        )
        rows = [
            (item["chassis"], item["id"], item["state"], item["speed"])
            for item in fans["items"]
        ]
        self.assertEqual(
            rows,
            [
                (1, "TRAY1", "Normal", None),
                (1, "FAN1", "Normal", "7828"),
                (1, "FAN2", "Normal", "7684"),
                (1, "TRAY2", "Normal", None),
                (1, "FAN1", "Normal", "7953"),
                (2, "TRAY1", "Normal", None),
                (2, "FAN1", "Normal", "6973"),
            ],
        )

    def test_normal_sample_emits_no_fan_risk(self) -> None:
        environment = _env({"fan": _read("h3c_s9810_standard", "fan.txt")})
        analysis = _analyze(_root_with("lab-fan", environment))
        self.assertEqual(_risks(analysis, "lab-fan"), [])
        self.assertEqual(_warnings(analysis, "lab-fan"), [])

    def test_status_fault_is_kept(self) -> None:
        text = "Chassis 3:\nFan-tray 2:\n\nStatus : Fault\n"
        fans = _env({"fan": text})["fans"]
        self.assertEqual(fans["count"], 1)
        item = fans["items"][0]
        self.assertEqual(item["chassis"], 3)
        self.assertEqual(item["id"], "TRAY2")
        self.assertEqual(item["state"], "Fault")
        analysis = _analyze(_root_with("lab-tray", _env({"fan": text})))
        risks = _risks(analysis, "lab-tray")
        self.assertEqual([row["code"] for row in risks], ["env_fan_fault"])
        self.assertEqual(risks[0]["deduction"], 8)
        self.assertIn("3/TRAY2", risks[0]["problem"])


class TestS9810Temperature(unittest.TestCase):
    def test_chassis_slot_sensor_do_not_shift(self) -> None:
        temp = _env({"environment": _read("h3c_s9810_standard", "environment.txt")})[
            "temperature"
        ]
        self.assertEqual(temp["source"], "environment")
        self.assertEqual(temp["count"], 3)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 48)
        by_key = {
            (item["chassis"], item["slot"], item["sensor"]): item for item in temp["items"]
        }
        first = by_key[(1, 1, "hotspot 1")]
        self.assertEqual(first["current_c"], 28)
        self.assertEqual(first["lower_c"], 0)
        self.assertEqual(first["upper_c"], 80)
        self.assertEqual(first["status"], "Normal")
        shifted = by_key[(1, 10, "hotspot 2")]
        self.assertEqual(shifted["current_c"], 48)
        self.assertEqual(shifted["upper_c"], 75)
        self.assertEqual(shifted["status"], "Normal")
        other = by_key[(2, 5, "hotspot 3")]
        self.assertEqual(other["current_c"], 45)
        self.assertEqual(other["status"], "Normal")


class TestS5120EITemperature(unittest.TestCase):
    def test_four_columns_keep_limits_and_do_not_score(self) -> None:
        temp = _env(
            {"environment": _read("h3c_s5120ei_standard", "environment.txt")}
        )["temperature"]
        self.assertEqual(temp["count"], 2)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 59)
        under, over = temp["items"]
        self.assertEqual(under["slot"], 1)
        self.assertEqual(under["current_c"], 37)
        self.assertEqual(under["lower_c"], 0)
        self.assertEqual(under["upper_c"], 55)
        self.assertEqual(under["status"], "Normal")
        self.assertIsNone(under["sensor"])
        self.assertEqual(over["current_c"], 59)
        self.assertEqual(over["upper_c"], 55)
        self.assertEqual(over["status"], "AboveUpper")
        self.assertNotEqual(over["status"], "Normal")
        analysis = _analyze(
            _root_with(
                "lab-ei",
                _env({"environment": _read("h3c_s5120ei_standard", "environment.txt")}),
            )
        )
        codes = [row["code"] for row in _risks(analysis, "lab-ei")]
        self.assertNotIn("temperature_abnormal", codes)
        self.assertEqual(_warnings(analysis, "lab-ei"), [])

    def test_equal_to_upper_stays_normal(self) -> None:
        text = (
            "SlotNo Temperature Lower limit Upper limit\n"
            "1 55 0 55\n"
        )
        item = _env({"environment": text})["temperature"]["items"][0]
        self.assertEqual(item["status"], "Normal")
        self.assertEqual(item["current_c"], 55)
        self.assertEqual(item["upper_c"], 55)


class TestS5120SITemperature(unittest.TestCase):
    def test_hotspot_row_uses_preceding_slot(self) -> None:
        temp = _env(
            {"environment": _read("h3c_s5120si_standard", "environment.txt")}
        )["temperature"]
        self.assertEqual(temp["source"], "environment")
        self.assertEqual(temp["count"], 2)
        self.assertEqual(temp["abnormal"], 0)
        first, second = temp["items"]
        self.assertEqual(first["chassis"], None)
        self.assertEqual(first["slot"], 1)
        self.assertEqual(first["sensor"], "hotspot 1")
        self.assertEqual(first["current_c"], 45)
        self.assertIsNone(first["lower_c"])
        self.assertEqual(first["upper_c"], 105)
        self.assertEqual(first["status"], "Normal")
        self.assertEqual(second["slot"], 2)
        self.assertEqual(second["current_c"], 60)
        self.assertEqual(second["status"], "Normal")

    def test_na_temperature_is_not_a_normal_row(self) -> None:
        text = "Slot 1\nhotspot 1 NA NA 105 110 NA\n"
        temp = _env({"environment": text})["temperature"]
        self.assertEqual(temp["count"], 0)
        self.assertEqual(temp["source"], "environment")
        self.assertIsNone(temp["max_c"])


class TestS5130SPowerTable(unittest.TestCase):
    def test_mode_column_is_not_a_fault(self) -> None:
        power = _env({"power": _read("h3c_s5130s_standard", "power.txt")})["power"]
        self.assertEqual(power["source"], "power")
        self.assertEqual(power["count"], 2)
        self.assertEqual(power["supplying"], 2)
        self.assertEqual(power["items"][0]["chassis"], 1)
        self.assertEqual(power["items"][0]["id"], "PWR1")
        self.assertEqual(power["items"][0]["state"], "Normal")
        self.assertEqual(power["items"][0]["mode"], "AC")
        self.assertEqual(power["items"][1]["id"], "PWR2")
        self.assertEqual(power["items"][1]["state"], "Normal")
        self.assertEqual(power["items"][1]["mode"], "AC")
        analysis = _analyze(
            _root_with("lab-s5130", _env({"power": _read("h3c_s5130s_standard", "power.txt")}))
        )
        self.assertEqual(_risks(analysis, "lab-s5130"), [])
        self.assertEqual(_warnings(analysis, "lab-s5130"), [])


class TestExistingLayoutsStay(unittest.TestCase):
    def test_s10506_rows_do_not_shift_into_chassis_columns(self) -> None:
        temp = _env({"environment": _read("h3c_s10506_standard", "environment.txt")})[
            "temperature"
        ]
        self.assertEqual(temp["count"], 14)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 47)
        first = temp["items"][0]
        self.assertIsNone(first["chassis"])
        self.assertEqual(first["slot"], 0)
        self.assertEqual(first["sensor"], "hotspot 1")
        self.assertEqual(first["current_c"], 35)
        self.assertEqual(first["lower_c"], 0)
        self.assertEqual(first["upper_c"], 80)
        self.assertEqual(first["status"], "Normal")

    def test_warning_and_alarm_thresholds_still_score(self) -> None:
        warning = _env({"environment": "1 hotspot 1 80 0 80 95 NA\n"})["temperature"]
        self.assertEqual(warning["abnormal"], 1)
        self.assertEqual(warning["items"][0]["status"], "Warning")
        alarm = _env({"environment": "1 hotspot 1 95 0 80 95 NA\n"})["temperature"]
        self.assertEqual(alarm["items"][0]["status"], "Alarm")
        self.assertEqual(alarm["abnormal"], 1)
        below = _env({"environment": "1 hotspot 1 79 0 80 95 NA\n"})["temperature"]
        self.assertEqual(below["items"][0]["status"], "Normal")
        self.assertEqual(below["abnormal"], 0)
        analysis = _analyze(_root_with("lab-hot", _env({"environment": "1 hotspot 1 95 0 80 95 NA\n"})))
        risks = _risks(analysis, "lab-hot")
        self.assertEqual([row["code"] for row in risks], ["temperature_abnormal"])
        self.assertEqual(risks[0]["severity"], "P2")
        self.assertEqual(risks[0]["deduction"], 5)

    def test_s5120_multiline_fan_fault_still_p1(self) -> None:
        environment = _env(
            {
                "fan": _read("h3c_s5120ei_standard", "fan.txt"),
                "power": _read("h3c_s5120ei_standard", "power.txt"),
            }
        )
        self.assertEqual(environment["fans"]["items"][0]["state"], "Fault")
        self.assertEqual(environment["power"]["items"][0]["state"], "Normal")
        analysis = _analyze(_root_with("lab-ei-fan", environment))
        risks = _risks(analysis, "lab-ei-fan")
        self.assertEqual([row["code"] for row in risks], ["env_fan_fault"])
        self.assertEqual(risks[0]["severity"], "P1")
        self.assertEqual(risks[0]["deduction"], 8)
        self.assertIn("1/FAN1", risks[0]["problem"])

    def test_s5130_multiline_fan_stays_normal(self) -> None:
        fans = _env({"fan": _read("h3c_s5130s_standard", "fan.txt")})["fans"]
        self.assertEqual(fans["count"], 1)
        self.assertEqual(fans["items"][0]["id"], "FAN1")
        self.assertEqual(fans["items"][0]["state"], "Normal")
        self.assertEqual(fans["items"][0]["chassis"], 1)


class TestUnparsedSectionsStillWarn(unittest.TestCase):
    def test_unknown_text_stays_count_zero(self) -> None:
        environment = _env(
            {
                "power": "Power supply status:\nnot a PowerID table\n",
                "fan": "Fan block:\nnot a fan-tray\n",
                "environment": _read("h3c_s5120ei_standard", "environment.txt"),
            }
        )
        self.assertEqual(environment["power"]["count"], 0)
        self.assertEqual(environment["power"]["source"], "power")
        self.assertEqual(environment["fans"]["count"], 0)
        self.assertEqual(environment["fans"]["source"], "fan")
        self.assertEqual(environment["temperature"]["count"], 2)
        analysis = _analyze(_root_with("lab-mix", environment))
        warnings = _warnings(analysis, "lab-mix")
        messages = [row["message"] for row in warnings]
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all(row["code"] == "environment_unparsed" for row in warnings))
        self.assertTrue(any("电源" in message for message in messages))
        self.assertTrue(any("风扇" in message for message in messages))
        self.assertFalse(any("温度" in message for message in messages))
        self.assertEqual(_risks(analysis, "lab-mix"), [])

    def test_unknown_temperature_still_warns(self) -> None:
        environment = _env({"environment": "System temperature information:\nBoard is fine\n"})
        self.assertEqual(environment["temperature"]["count"], 0)
        self.assertEqual(environment["temperature"]["source"], "environment")
        analysis = _analyze(_root_with("lab-temp", environment))
        warnings = _warnings(analysis, "lab-temp")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["code"], "environment_unparsed")
        self.assertIn("温度", warnings[0]["message"])
        self.assertEqual(_risks(analysis, "lab-temp"), [])
