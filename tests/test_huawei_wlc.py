"""
Regression tests for Huawei WLC basic profile (AC6005).

WLC shares the switch/firewall command table. Parser is driven against
live fixtures from dev-16. SSH helper covers HUAWEI-1.5 two-step pubkey.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.collect import _cli_rejected_message  # noqa: E402
from aion.parsers.huawei_basic import parse_huawei_basic  # noqa: E402
from aion.profiles.basic import get_basic_commands  # noqa: E402
from aion.ssh.client import _remote_needs_twostep_pubkey  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load_raw(device_dir: Path) -> dict[str, str]:
    mapping = {
        "version": "display_version.txt",
        "esn": "display_esn.txt",
        "cpu": "display_cpu-usage.txt",
        "memory": "display_memory-usage.txt",
        "interface_brief": "display_interface_brief.txt",
    }
    out: dict[str, str] = {}
    for key, filename in mapping.items():
        path = device_dir / filename
        if path.is_file():
            out[key] = path.read_text(encoding="utf-8")
    return out


class TestHuaweiWlcCommands(unittest.TestCase):
    def test_wlc_shares_switch_and_firewall_command_table(self) -> None:
        switch = [c.command for c in get_basic_commands("Huawei", "switch")]
        firewall = [c.command for c in get_basic_commands("Huawei", "firewall")]
        wlc = [c.command for c in get_basic_commands("Huawei", "wlc")]
        self.assertEqual(switch, firewall)
        self.assertEqual(switch, wlc)
        required = {c.command for c in get_basic_commands("Huawei", "wlc") if c.required}
        self.assertEqual(
            required,
            {
                "display version",
                "display cpu-usage",
                "display memory-usage",
                "display interface brief",
                "display current-configuration",
            },
        )

    def test_cli_reject_detected_on_short_unrecognized(self) -> None:
        msg = _cli_rejected_message(
            " ^\nError: Unrecognized command found at '^' position.\n"
        )
        self.assertIsNotNone(msg)
        self.assertIn("Unrecognized command", msg or "")

    def test_cli_reject_detected_on_invalid_input(self) -> None:
        msg = _cli_rejected_message(
            " ^\nError: Invalid input detected at '^' marker.\n"
        )
        self.assertIsNotNone(msg)
        self.assertIn("Invalid input", msg or "")

    def test_cli_reject_not_triggered_on_long_config(self) -> None:
        body = (
            "interface GigabitEthernet0/0/1\n description unrecognized command lab\n"
            * 40
        )
        self.assertGreater(len(body), 800)
        self.assertIsNone(_cli_rejected_message(body))

    def test_huawei_15_needs_twostep_pubkey(self) -> None:
        self.assertTrue(_remote_needs_twostep_pubkey("SSH-2.0-HUAWEI-1.5"))
        self.assertFalse(_remote_needs_twostep_pubkey("SSH-2.0-VRP"))
        self.assertFalse(_remote_needs_twostep_pubkey(""))


class TestParseHuaweiAc6005(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = _load_raw(_FIXTURES / "huawei_ac6005")
        assert "version" in cls.raw, "missing AC6005 version fixture"

    def test_identity_from_live_wlc_fixture(self) -> None:
        parsed = parse_huawei_basic(self.raw)
        identity = parsed["identity"]
        self.assertIn("AC6005", identity["model"] or "")
        self.assertIn("AC6005", identity["vrp_version"] or "")
        self.assertIn("V200R008", identity["software_version"] or "")
        self.assertIsNotNone(identity["uptime"])
        self.assertTrue(identity["esns"])
        self.assertEqual(identity["serial_number"], identity["esns"][0])
        self.assertTrue(
            any(e.startswith("2102") for e in identity["esns"]),
            msg=f"unexpected ESN list: {identity['esns']}",
        )

    def test_resources_cpu_memory(self) -> None:
        parsed = parse_huawei_basic(self.raw)
        cpu = parsed["resources"]["cpu"]
        mem = parsed["resources"]["memory"]
        self.assertIsInstance(cpu["system_cpu_usage_percent"], float)
        self.assertGreaterEqual(cpu["system_cpu_usage_percent"], 0.0)
        self.assertIsInstance(mem["memory_using_percent"], float)
        self.assertGreaterEqual(mem["memory_using_percent"], 0.0)
        self.assertIsNotNone(mem["total"])
        self.assertIsNotNone(mem["used"])

    def test_interfaces_counts(self) -> None:
        parsed = parse_huawei_basic(self.raw)
        interfaces = parsed["interfaces"]
        self.assertGreater(interfaces["total"], 0)
        self.assertEqual(
            interfaces["total"],
            interfaces["up"]
            + interfaces["down"]
            + interfaces["admin_down"]
            + interfaces["other"],
        )
        sample_names = " ".join(i["name"] for i in interfaces["interfaces_sample"])
        self.assertIn("GigabitEthernet", sample_names)


if __name__ == "__main__":
    unittest.main()
