"""LAN-148: Huawei USG and AC standard environment layouts.

The power, fan, and temperature shapes below used to parse as zero rows.
A CPU/memory ``display health`` table is not a temperature source. No
command-table, threshold, or deduction change.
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
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_DAY = date(2026, 10, 20)


def _read(folder: str, name: str) -> str:
    return (_FIXTURES / folder / name).read_text(encoding="utf-8")


def _env(outputs: dict[str, str]) -> dict:
    return parse_huawei_standard(outputs)["environment"]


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
    meta: dict | None = None,
) -> Path:
    root = Path(tempfile.mkdtemp())
    _write_json(
        root / "docs" / "device-inventory.json",
        [
            {
                "id": device_id,
                "hostname": f"HOST-{device_id}",
                "management_ip": "10.0.0.1",
                "vendor": "Huawei",
                "device_type": "switch",
                "role": "access",
                "enabled": True,
            }
        ],
    )
    day = root / "data" / _DAY.isoformat() / device_id
    _write_json(day / "environment.json", environment)
    _write_json(day / "config_backup.json", {"collected": True})
    if meta is not None:
        _write_json(day / "meta_standard.json", meta)
    return root


def _risks(analysis: dict, device_id: str) -> list[dict]:
    return [row for row in analysis["risks"] if row["device_id"] == device_id]


def _warnings(analysis: dict, device_id: str) -> list[dict]:
    return [
        row
        for row in analysis.get("parse_warnings") or []
        if row.get("device_id") == device_id
    ]


def _usg_outputs() -> dict[str, str]:
    return {
        "power": _read("huawei_usg9560_standard", "power.txt"),
        "fan": _read("huawei_usg9560_standard", "fan.txt"),
        "health": _read("huawei_usg9560_standard", "health.txt"),
    }


def _ac_outputs() -> dict[str, str]:
    return {
        "power": _read("huawei_ac6005_standard", "power.txt"),
        "fan": _read("huawei_ac6005_standard", "fan.txt"),
        "temperature": _read("huawei_ac6005_standard", "temperature.txt"),
    }


class TestUsgPowerAndFan(unittest.TestCase):
    def test_power_keeps_number_mode_and_raw_composite(self) -> None:
        power = _env(_usg_outputs())["power"]
        self.assertEqual(power["source"], "power")
        self.assertEqual(power["count"], 2)
        self.assertEqual(power["present"], 2)
        self.assertEqual(power["supplying"], 0)
        by_id = {item["id"]: item for item in power["items"]}
        self.assertEqual(set(by_id), {"16", "17"})
        for item in by_id.values():
            self.assertEqual(item["online"], "Yes")
            self.assertEqual(item["mode"], "DC")
            self.assertEqual(item["state"], "Normal")
            self.assertEqual(item["composite"], "Abnormal(0)/Normal(2)")
            self.assertNotIn("abnormal", item["state"].lower())

    def test_composite_is_not_an_env_power_fault(self) -> None:
        environment = _env(_usg_outputs())
        analysis = _analyze(_root_with("lab-usg", environment))
        codes = [row["code"] for row in _risks(analysis, "lab-usg")]
        self.assertNotIn("env_power_fault", codes)
        self.assertNotIn("env_fan_fault", codes)
        self.assertNotIn("temperature_abnormal", codes)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_fan_blocks_keep_slot_presence_and_speed(self) -> None:
        fans = _env(_usg_outputs())["fans"]
        self.assertEqual(fans["source"], "fan")
        self.assertEqual(fans["count"], 2)
        self.assertEqual(fans["present"], 2)
        by_slot = {item["chassis"]: item for item in fans["items"]}
        self.assertEqual(set(by_slot), {18, 19})
        for item in by_slot.values():
            self.assertEqual(item["id"], "1")
            self.assertEqual(item["online"], "Yes")
            self.assertEqual(item["speed"], "50%")
            self.assertEqual(item["mode"], "AUTO")
            self.assertIsNone(item["state"])

    def test_cpu_memory_health_is_not_a_temperature_source(self) -> None:
        env = _env(_usg_outputs())
        temp = env["temperature"]
        self.assertIsNone(temp["source"])
        self.assertEqual(temp["count"], 0)
        self.assertEqual(temp["items"], [])
        self.assertIsNone(temp["max_c"])
        self.assertEqual(env["inputs"]["temperature"], ["temperature"])
        self.assertNotIn("health", env["inputs"]["temperature"])

    def test_failed_temperature_stays_unevaluated_when_health_is_cpu(self) -> None:
        environment = _env(_usg_outputs())
        meta = {
            "profile": "standard",
            "success": True,
            "commands": [
                {
                    "name": "temperature",
                    "ok": False,
                    "error": "Error:Too many parameters found at '^' position.",
                    "bytes": 52,
                    "nonblank": True,
                },
                {
                    "name": "health",
                    "ok": True,
                    "bytes": 200,
                    "nonblank": True,
                },
                {"name": "power", "ok": True, "bytes": 180, "nonblank": True},
                {"name": "fan", "ok": True, "bytes": 180, "nonblank": True},
            ],
        }
        analysis = _analyze(_root_with("lab-usg", environment, meta))
        warnings = _warnings(analysis, "lab-usg")
        temp_warnings = [row for row in warnings if row["message"].startswith("温度")]
        self.assertEqual(len(temp_warnings), 1, warnings)
        self.assertEqual(temp_warnings[0]["code"], "command_failed")
        self.assertIn("未评估", temp_warnings[0]["message"])
        self.assertIn("temperature", temp_warnings[0]["message"])
        self.assertNotIn("health", temp_warnings[0]["message"])
        self.assertFalse(
            any(row["code"] == "environment_unparsed" and "温度" in row["message"] for row in warnings)
        )
        self.assertFalse(
            any(row["code"] == "environment_unparsed" and row["message"].startswith(("电源", "风扇"))
                for row in warnings)
        )
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertNotIn(
            "temperature_abnormal",
            [row["code"] for row in _risks(analysis, "lab-usg")],
        )


class TestAcEnvironment(unittest.TestCase):
    def test_temperature_columns_stay_in_place(self) -> None:
        temp = _env(_ac_outputs())["temperature"]
        self.assertEqual(temp["source"], "temperature")
        self.assertEqual(temp["count"], 1)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 35)
        item = temp["items"][0]
        self.assertEqual(item["slot"], 0)
        self.assertEqual(item["sensor"], "TEMP")
        self.assertEqual(item["status"], "NORMAL")
        self.assertEqual(item["upper_c"], 58)
        self.assertEqual(item["lower_c"], 0)
        self.assertEqual(item["current_c"], 35)

    def test_power_row_keeps_id_presence_mode_and_state(self) -> None:
        power = _env(_ac_outputs())["power"]
        self.assertEqual(power["source"], "power")
        self.assertEqual(power["count"], 1)
        self.assertEqual(power["present"], 1)
        item = power["items"][0]
        self.assertEqual(item["id"], "PWRI")
        self.assertEqual(item["online"], "Yes")
        self.assertEqual(item["mode"], "AC")
        self.assertEqual(item["state"], "Normal")
        self.assertNotIn("composite", item)

    def test_fan_sentence_does_not_need_a_table(self) -> None:
        fans = _env(_ac_outputs())["fans"]
        self.assertEqual(fans["source"], "fan")
        self.assertEqual(fans["count"], 1)
        self.assertEqual(fans["present"], 1)
        item = fans["items"][0]
        self.assertEqual(item["chassis"], 0)
        self.assertEqual(item["id"], "FAN0")
        self.assertEqual(item["online"], "Present")
        self.assertEqual(item["state"], "Normal")
        self.assertIsNone(item["speed"])

    def test_parsed_sections_are_not_unparsed_and_not_new_risks(self) -> None:
        environment = _env(_ac_outputs())
        analysis = _analyze(_root_with("lab-ac", environment))
        warnings = _warnings(analysis, "lab-ac")
        self.assertFalse(any(row["code"] == "environment_unparsed" for row in warnings))
        codes = [row["code"] for row in _risks(analysis, "lab-ac")]
        self.assertNotIn("env_power_fault", codes)
        self.assertNotIn("env_fan_fault", codes)
        self.assertNotIn("temperature_abnormal", codes)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)


class TestTemperatureSourceSelection(unittest.TestCase):
    def test_health_temperature_rows_still_fall_back(self) -> None:
        env = _env({"health": "0 NA 1 Normal 35 0 3 60 58\n"})
        temp = env["temperature"]
        self.assertEqual(temp["source"], "health")
        self.assertEqual(temp["count"], 1)
        self.assertEqual(temp["max_c"], 35)
        self.assertEqual(temp["items"][0]["upper_c"], 60)
        self.assertEqual(env["inputs"]["temperature"], ["temperature", "health"])

    def test_blank_temperature_and_blank_health_still_declare_both(self) -> None:
        env = _env({})
        self.assertIsNone(env["temperature"]["source"])
        self.assertEqual(env["inputs"]["temperature"], ["temperature", "health"])

    def test_unrecognized_text_still_warns(self) -> None:
        env = _env({"fan": "Fan tray layout is not one of the known rows\n"})
        self.assertEqual(env["fans"]["source"], "fan")
        self.assertEqual(env["fans"]["count"], 0)
        analysis = _analyze(_root_with("lab-unknown", env))
        warnings = _warnings(analysis, "lab-unknown")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["code"], "environment_unparsed")
        self.assertIn("风扇", warnings[0]["message"])
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
