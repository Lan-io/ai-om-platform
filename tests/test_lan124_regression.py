"""LAN-124 regression: environment sources, unparsed warnings, env faults.

Covers the LAN-121 Phase 2 FAIL follow-ups:
- ``environment.<section>.source`` names the outputs key that carried output;
  ``None`` when the command was empty or a "There is no <x> information"
  notice.
- ``environment_unparsed`` parse warning when a section has a source but
  parsed 0 items (visibility only, no deduction).
- ``env_power_fault`` / ``env_fan_fault`` P1/8 risk rows from environment
  items whose state is Fault/Fail/Abnormal/Error (Absent excluded; power
  deduped against ``alarm_power_fault``).
- Cockpit read model marks a warning-only device ``parse_warning``.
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
from aion.cockpit.read_model import assemble_day  # noqa: E402

_DAY = date(2026, 10, 10)
_DAY_ISO = _DAY.isoformat()


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _device(
    device_id: str,
    *,
    vendor: str = "H3C",
    role: str = "access",
) -> dict:
    return {
        "id": device_id,
        "hostname": f"HOST-{device_id}",
        "management_ip": "10.0.0.1",
        "vendor": vendor,
        "device_type": "switch",
        "role": role,
        "enabled": True,
    }


def _root_with(device_id: str, environment: dict, *, vendor: str = "H3C") -> Path:
    """Temp root: inventory + data/<day>/<id>/environment.json."""
    root = Path(tempfile.mkdtemp())
    _write_json(
        root / "docs" / "device-inventory.json", [_device(device_id, vendor=vendor)]
    )
    _write_json(
        root / "data" / _DAY_ISO / device_id / "environment.json", environment
    )
    _write_json(
        root / "data" / _DAY_ISO / device_id / "config_backup.json",
        {"collected": True},
    )
    return root


def _analyze(root: Path) -> dict:
    snapshot = load_day(_DAY, root=root)
    analysis = analyze_day(snapshot)
    # Same wiring as report/cli.py: analysis.json carries flattened warnings.
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    return analysis


def _device_warnings(analysis: dict, device_id: str) -> list[dict]:
    return [
        w
        for w in analysis.get("parse_warnings") or []
        if w.get("device_id") == device_id
    ]


def _device_risks(analysis: dict, device_id: str) -> list[dict]:
    return [r for r in analysis["risks"] if r["device_id"] == device_id]


class TestEnvironmentUnparsedWarning(unittest.TestCase):
    def test_source_set_count_zero_emits_for_all_sections(self) -> None:
        root = _root_with(
            "dev-x",
            {
                "power": {"source": "power", "count": 0, "items": []},
                "fans": {"source": "fan", "count": 0, "items": []},
                "temperature": {
                    "source": "environment",
                    "count": 0,
                    "abnormal": 0,
                    "max_c": None,
                    "items": [],
                },
            },
        )
        analysis = _analyze(root)
        warnings = _device_warnings(analysis, "dev-x")
        messages = [w["message"] for w in warnings]
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all(w["code"] == "environment_unparsed" for w in warnings))
        self.assertTrue(any("温度" in m for m in messages))
        self.assertTrue(any("电源" in m for m in messages))
        self.assertTrue(any("风扇" in m for m in messages))
        self.assertTrue(any("（power）" in m for m in messages))
        self.assertEqual(analysis["risks"], [])

    def test_source_none_or_count_positive_emits_nothing(self) -> None:
        root = _root_with(
            "dev-x",
            {
                "power": {"source": None, "count": 0, "items": []},
                "fans": {
                    "source": "fan",
                    "count": 1,
                    "items": [
                        {
                            "chassis": 1,
                            "id": "FAN1",
                            "online": "Present",
                            "state": "Normal",
                        }
                    ],
                },
                "temperature": {"source": None, "count": 0, "items": []},
            },
        )
        analysis = _analyze(root)
        self.assertEqual(_device_warnings(analysis, "dev-x"), [])
        self.assertEqual(_device_risks(analysis, "dev-x"), [])


class TestEnvironmentHardwareFaultRisks(unittest.TestCase):
    def test_fan_fault_emits_env_fan_fault_p1(self) -> None:
        root = _root_with(
            "dev-fan",
            {
                "fans": {
                    "source": "fan",
                    "count": 1,
                    "items": [
                        {
                            "chassis": 1,
                            "id": "FAN1",
                            "online": "Present",
                            "state": "Fault",
                        }
                    ],
                }
            },
        )
        analysis = _analyze(root)
        risks = _device_risks(analysis, "dev-fan")
        env = [r for r in risks if r["code"] == "env_fan_fault"]
        self.assertEqual(len(env), 1)
        self.assertEqual(env[0]["severity"], "P1")
        self.assertEqual(env[0]["deduction"], 8)
        self.assertIn("1/FAN1", env[0]["problem"])
        self.assertEqual(analysis["health_score"], 92)
        self.assertEqual(analysis["risk_level"], "HIGH")

    def test_dptech_power_abnormal_emits_env_power_fault(self) -> None:
        root = _root_with(
            "dev-pwr",
            {
                "power": {
                    "source": "power",
                    "count": 2,
                    "items": [
                        {
                            "chassis": None,
                            "id": "PWR0",
                            "online": "Abnormal",
                            "state": "Abnormal",
                        },
                        {
                            "chassis": None,
                            "id": "PWR1",
                            "online": "Present",
                            "state": "Normal",
                        },
                    ],
                }
            },
            vendor="DPtech",
        )
        analysis = _analyze(root)
        risks = _device_risks(analysis, "dev-pwr")
        env = [r for r in risks if r["code"] == "env_power_fault"]
        self.assertEqual(len(env), 1)
        self.assertEqual(env[0]["severity"], "P1")
        self.assertEqual(env[0]["deduction"], 8)
        self.assertIn("PWR0", env[0]["problem"])
        self.assertNotIn("PWR1", env[0]["problem"])

    def test_power_fault_deduped_against_alarm_power_fault(self) -> None:
        root = _root_with(
            "dev-both",
            {
                "power": {
                    "source": "power",
                    "count": 1,
                    "items": [
                        {
                            "chassis": 1,
                            "id": "PWR1",
                            "online": "Present",
                            "state": "Fault",
                        }
                    ],
                }
            },
        )
        _write_json(
            root / "data" / _DAY_ISO / "dev-both" / "alarms.json",
            {
                "active_count": 1,
                "active_sample": ["Power 1 is faulty"],
                "recent_log_sample": [],
            },
        )
        analysis = _analyze(root)
        risks = _device_risks(analysis, "dev-both")
        codes = [r["code"] for r in risks]
        self.assertIn("alarm_power_fault", codes)
        self.assertNotIn("env_power_fault", codes)

    def test_absent_and_missing_state_items_emit_no_risk(self) -> None:
        root = _root_with(
            "dev-abs",
            {
                "power": {
                    "source": "power",
                    "count": 1,
                    "items": [
                        {
                            "chassis": 1,
                            "id": "PWR2",
                            "online": "Absent",
                            "state": "Absent",
                        }
                    ],
                },
                # Huawei fan items carry no ``state`` key.
                "fans": {
                    "source": "fan",
                    "count": 1,
                    "items": [
                        {
                            "chassis": 18,
                            "id": "FAN1",
                            "online": "Present",
                            "speed": "50%",
                            "mode": "AUTO",
                        }
                    ],
                },
            },
            vendor="Huawei",
        )
        analysis = _analyze(root)
        self.assertEqual(_device_risks(analysis, "dev-abs"), [])


class TestTemperatureAbnormalRiskRow(unittest.TestCase):
    """F-7: the pre-existing ``temperature_abnormal`` P2 row has no coverage."""

    def _env(self, abnormal: int) -> dict:
        return {
            "temperature": {
                "source": "environment",
                "count": 1,
                "abnormal": abnormal,
                "max_c": 75,
                "items": [
                    {
                        "slot": 0,
                        "sensor": "cpu",
                        "status": "Abnormal" if abnormal else "Normal",
                        "current_c": 75,
                        "upper_c": None,
                    }
                ],
            }
        }

    def test_abnormal_temperature_emits_p2_deduction_5(self) -> None:
        root = _root_with("dev-hot", self._env(1))
        analysis = _analyze(root)
        risks = _device_risks(analysis, "dev-hot")
        self.assertEqual(len(risks), 1)
        self.assertEqual(risks[0]["code"], "temperature_abnormal")
        self.assertEqual(risks[0]["severity"], "P2")
        self.assertEqual(risks[0]["deduction"], 5)
        self.assertIn("75", risks[0]["problem"])
        self.assertEqual(analysis["health_score"], 95)

    def test_zero_abnormal_emits_no_row(self) -> None:
        root = _root_with("dev-ok2", self._env(0))
        analysis = _analyze(root)
        codes = [r["code"] for r in _device_risks(analysis, "dev-ok2")]
        self.assertNotIn("temperature_abnormal", codes)


class TestCockpitParseWarningStatus(unittest.TestCase):
    def test_warning_only_device_is_parse_warning(self) -> None:
        root = _root_with(
            "dev-warn",
            {
                "fans": {"source": "fan", "count": 0, "items": []},
            },
        )
        analysis = _analyze(root)
        self.assertEqual(analysis["risks"], [])
        _write_json(
            root / "reports" / _DAY_ISO / "analysis.json", analysis
        )
        summary = assemble_day(root, _DAY, load_details=False)
        device = next(d for d in summary.devices if d.device_id == "dev-warn")
        self.assertEqual(device.status, "parse_warning")
        self.assertTrue(device.parse_warning)


if __name__ == "__main__":
    unittest.main()
