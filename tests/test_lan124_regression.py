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
- ``inspected[].outcome`` / ``counts`` / ``charts.outcome`` split
  warning-only devices out of ``ok`` into ``parse_warning`` (解析待确认).
- ``env_source(kind=...)`` scopes "There is no <x> information" notices to
  the matching section in combined outputs (DPtech ``environment``).
"""

from __future__ import annotations

import json
import re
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
from aion.parsers.dptech_standard import parse_dptech_standard  # noqa: E402
from aion.parsers.h3c_standard import parse_h3c_standard  # noqa: E402
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402
from aion.report import generate_daily_report  # noqa: E402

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


def _multi_root(devices: list[tuple[str, dict]], *, vendor: str = "H3C") -> Path:
    """Temp root: multi-device inventory + per-device environment/backup JSON."""
    root = Path(tempfile.mkdtemp())
    _write_json(
        root / "docs" / "device-inventory.json",
        [_device(device_id, vendor=vendor) for device_id, _env in devices],
    )
    for device_id, environment in devices:
        day_dir = root / "data" / _DAY_ISO / device_id
        _write_json(day_dir / "environment.json", environment)
        _write_json(day_dir / "config_backup.json", {"collected": True})
    return root


_DPTECH_ENV_FIXTURE = (
    Path(__file__).resolve().parent
    / "fixtures"
    / "dptech_lsw6600_standard"
    / "environment.txt"
)

_ENV_OK = {
    "power": {
        "source": "power",
        "present": 1,
        "supplying": 1,
        "count": 1,
        "items": [
            {
                "chassis": 1,
                "id": "PWR1",
                "online": "Present",
                "state": "Normal",
            }
        ],
    },
    "fans": {
        "source": "fan",
        "present": 1,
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
}

_ENV_WARN = {"fans": {"source": "fan", "present": 0, "count": 0, "items": []}}

_ENV_RISK = {
    "fans": {
        "source": "fan",
        "present": 0,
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
}


def _report_root() -> Path:
    """dev-ok normal / dev-warn fan unparsed / dev-risk fan fault."""
    return _multi_root(
        [
            ("dev-ok", _ENV_OK),
            ("dev-warn", _ENV_WARN),
            ("dev-risk", _ENV_RISK),
        ]
    )


def _inspected_row(analysis: dict, device_id: str) -> dict:
    return next(
        row for row in analysis["inspected"] if row["device_id"] == device_id
    )


def _html_row(html: str, device_id: str) -> str:
    """Text of the 巡检设备一览 row for ``device_id`` (tags stripped)."""
    section = html.split("巡检设备一览", 1)[1]
    idx = section.find(f'<span class="sid">{device_id}</span>')
    assert idx >= 0, f"{device_id} row missing from 巡检设备一览"
    end = section.find("</tr>", idx)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", section[idx:end]))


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
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 8)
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
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 5)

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


class TestReportParseWarningOutcome(unittest.TestCase):
    """Review fix A: a warning-only device is ``parse_warning``, not ``ok``."""

    def test_warning_only_device_not_counted_ok(self) -> None:
        outputs = generate_daily_report(
            _DAY, root=_report_root(), write_markdown=False
        )
        analysis = json.loads(outputs.analysis.read_text(encoding="utf-8"))

        warnings = _device_warnings(analysis, "dev-warn")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["code"], "environment_unparsed")
        self.assertIn("风扇", warnings[0]["message"])

        outcomes = {
            row["device_id"]: row["outcome"] for row in analysis["inspected"]
        }
        self.assertEqual(outcomes["dev-ok"], "ok")
        self.assertEqual(outcomes["dev-warn"], "parse_warning")
        self.assertEqual(outcomes["dev-risk"], "risk")
        self.assertEqual(
            _inspected_row(analysis, "dev-warn")["parse_warning_count"], 1
        )
        self.assertEqual(
            _inspected_row(analysis, "dev-ok")["parse_warning_count"], 0
        )

        counts = analysis["counts"]
        self.assertEqual(counts["ok_devices"], 1)
        self.assertEqual(counts["parse_warning_devices"], 1)
        self.assertEqual(counts["risk_devices"], 1)
        self.assertEqual(counts["inspected"], 3)
        self.assertEqual(
            counts["ok_devices"]
            + counts["parse_warning_devices"]
            + counts["risk_devices"],
            counts["inspected"],
        )

        pie = {s["key"]: s["value"] for s in analysis["charts"]["outcome"]}
        self.assertEqual(pie["ok"], 1)
        self.assertEqual(pie["parse_warning"], 1)
        self.assertEqual(sum(pie.values()), 3)

        self.assertEqual(_device_risks(analysis, "dev-warn"), [])
        self.assertEqual(
            [r["code"] for r in _device_risks(analysis, "dev-risk")],
            ["env_fan_fault"],
        )

    def test_warning_does_not_change_score_or_risks(self) -> None:
        def risk_keys(analysis: dict) -> list[tuple]:
            return sorted(
                (r["device_id"], r["code"], r["severity"], r["deduction"])
                for r in analysis["risks"]
            )

        with_warn = _analyze(_report_root())
        without_warn = _analyze(
            _multi_root([("dev-ok", _ENV_OK), ("dev-risk", _ENV_RISK)])
        )
        self.assertEqual(risk_keys(with_warn), risk_keys(without_warn))
        # The parse-pending device has no P0–P2 row, so it counts as healthy.
        self.assertEqual(
            with_warn["healthy_devices"], without_warn["healthy_devices"] + 1
        )
        self.assertEqual(_inspected_row(with_warn, "dev-warn")["device_score"], 100)
        self.assertEqual(with_warn["risk_level"], without_warn["risk_level"])

    def test_html_shows_parse_pending_row_and_env_hint(self) -> None:
        outputs = generate_daily_report(
            _DAY, root=_report_root(), write_markdown=False
        )
        html = outputs.html.read_text(encoding="utf-8")

        warn_row = _html_row(html, "dev-warn")
        self.assertIn("解析待确认", warn_row)
        self.assertNotIn("正常", warn_row)
        ok_row = _html_row(html, "dev-ok")
        self.assertIn("正常", ok_row)
        self.assertNotIn("解析待确认", ok_row)

        lead = html.split('<p class="lead">P3 提示：', 1)[1].split("</p>", 1)[0]
        self.assertIn("环境段", lead)
        self.assertIn("未解析出条目", lead)
        legend = html.split("chart-legend", 1)[1].split("</ul>", 1)[0]
        self.assertIn("解析待确认 1", legend)

    def test_cockpit_status_matches_outcome(self) -> None:
        root = _report_root()
        generate_daily_report(_DAY, root=root, write_markdown=False)
        summary = assemble_day(root, _DAY, load_details=False)
        statuses = {d.device_id: d.status for d in summary.devices}
        self.assertEqual(statuses["dev-warn"], "parse_warning")
        self.assertEqual(statuses["dev-ok"], "healthy")
        self.assertEqual(statuses["dev-risk"], "warning")


class TestEnvSourceNoInfoScoping(unittest.TestCase):
    """Review fix B: a no-info notice suppresses only its own section."""

    def test_single_power_notice_is_not_source_and_no_warning(self) -> None:
        parsed = parse_huawei_standard(
            {"power": "Info: There is no power information.\n"}
        )
        self.assertIsNone(parsed["environment"]["power"]["source"])
        parsed_h3c = parse_h3c_standard(
            {"power": "There is no power information.\n"}
        )
        self.assertIsNone(parsed_h3c["environment"]["power"]["source"])

        root = _root_with("dev-hw", parsed["environment"], vendor="Huawei")
        analysis = _analyze(root)
        warnings = [
            w
            for w in _device_warnings(analysis, "dev-hw")
            if w["code"] == "environment_unparsed"
        ]
        self.assertEqual(warnings, [])

    def test_dptech_notice_only_environment_suppresses_all(self) -> None:
        parsed = parse_dptech_standard(
            {"environment": "Info: There is no power information.\n"}
        )
        env = parsed["environment"]
        self.assertIsNone(env["power"]["source"])
        self.assertIsNone(env["fans"]["source"])
        self.assertIsNone(env["temperature"]["source"])

    def test_dptech_combined_power_notice_keeps_fan_source(self) -> None:
        lines = _DPTECH_ENV_FIXTURE.read_text(encoding="utf-8").splitlines(
            keepends=True
        )
        text = (
            "".join(lines[:6])
            + "\nFan:\n- - - -\nFan tray 0 state: OK, speed level 3\n"
            + "\nPower:\n- - - -\nInfo: There is no power information.\n"
        )
        env = parse_dptech_standard({"environment": text})["environment"]
        self.assertIsNone(env["power"]["source"])
        self.assertEqual(env["power"]["count"], 0)
        self.assertEqual(env["fans"]["source"], "environment")
        self.assertEqual(env["fans"]["count"], 0)
        self.assertGreater(env["temperature"]["count"], 0)

        root = _root_with("dev-dp", env, vendor="DPtech")
        analysis = _analyze(root)
        warnings = [
            w
            for w in _device_warnings(analysis, "dev-dp")
            if w["code"] == "environment_unparsed"
        ]
        self.assertEqual(len(warnings), 1)
        self.assertIn("风扇", warnings[0]["message"])
        self.assertFalse(any("电源" in w["message"] for w in warnings))
        self.assertFalse(any("温度" in w["message"] for w in warnings))
        self.assertEqual(_device_risks(analysis, "dev-dp"), [])

    def test_dptech_combined_fan_notice_keeps_temperature_source(self) -> None:
        lines = _DPTECH_ENV_FIXTURE.read_text(encoding="utf-8").splitlines(
            keepends=True
        )
        text = (
            "Temperature(Celsius):\nBoard temp sensor A reading 41C\n"
            + "\nFan:\nThere is no fan information.\n\n"
            + "".join(lines[27:33])
        )
        env = parse_dptech_standard({"environment": text})["environment"]
        self.assertIsNone(env["fans"]["source"])
        self.assertEqual(env["temperature"]["source"], "environment")
        self.assertEqual(env["temperature"]["count"], 0)
        self.assertEqual(env["power"]["count"], 4)

        root = _root_with("dev-dp2", env, vendor="DPtech")
        analysis = _analyze(root)
        warnings = [
            w
            for w in _device_warnings(analysis, "dev-dp2")
            if w["code"] == "environment_unparsed"
        ]
        self.assertEqual(len(warnings), 1)
        self.assertIn("温度", warnings[0]["message"])
        self.assertFalse(any("电源" in w["message"] for w in warnings))
        self.assertFalse(any("风扇" in w["message"] for w in warnings))
        self.assertEqual(_device_risks(analysis, "dev-dp2"), [])


if __name__ == "__main__":
    unittest.main()
