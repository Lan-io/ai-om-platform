"""
Regression tests for Huawei basic profile covering switch + USG firewall.

Drives real shipped parsers/profile helpers against fixtures captured from live
devices (dev-07 USG9560, dev-02 S12700E, dev-08 S5720 version sample).
"""

from __future__ import annotations

import json
import sys
import unittest
from unittest import mock
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.inventory import InventoryError, resolve_device_ssh_key  # noqa: E402
from aion.parsers.huawei_basic import parse_huawei_basic  # noqa: E402
from aion.profiles.basic import get_basic_commands  # noqa: E402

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


class TestHuaweiBasicCommands(unittest.TestCase):
    def test_huawei_switch_and_firewall_share_command_table(self) -> None:
        switch_cmds = get_basic_commands("Huawei", device_type="switch")
        fw_cmds = get_basic_commands("Huawei", device_type="firewall")
        self.assertEqual(
            [c.command for c in switch_cmds],
            [c.command for c in fw_cmds],
        )
        names = [c.name for c in fw_cmds]
        self.assertIn("version", names)
        self.assertIn("cpu", names)
        self.assertIn("memory", names)
        self.assertIn("interface_brief", names)
        self.assertIn("current_configuration", names)
        # Required set used by collect success criteria
        required = {c.command for c in fw_cmds if c.required}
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

    def test_other_vendors_command_tables_intact(self) -> None:
        h3c = [c.command for c in get_basic_commands("H3C")]
        dptech = [c.command for c in get_basic_commands("DPtech")]
        self.assertIn("display version", h3c)
        self.assertIn("display brief interface", h3c)
        self.assertIn("show version", dptech)
        self.assertIn("show running-config", dptech)
        # Must not be forced through Huawei-only commands
        self.assertNotIn("display esn", h3c)
        self.assertNotIn("display esn", dptech)


class TestParseHuaweiUsg9560(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = _load_raw(_FIXTURES / "huawei_usg9560")
        assert "version" in cls.raw, "missing USG version fixture"

    def test_identity_from_live_usg_fixture(self) -> None:
        parsed = parse_huawei_basic(self.raw)
        identity = parsed["identity"]
        self.assertIn("USG9560", identity["model"] or "")
        self.assertIn("USG9560", identity["vrp_version"] or "")
        # Prefer VRP product line over board SoftWare "Version 5.160 RELEASE ..."
        self.assertIn("USG9560", identity["software_version"] or "")
        self.assertNotIn("RELEASE 0089", identity["software_version"] or "")
        self.assertIsNotNone(identity["uptime"])
        self.assertTrue(identity["esns"])
        self.assertEqual(identity["serial_number"], identity["esns"][0])
        self.assertTrue(
            any(e.startswith("2103") for e in identity["esns"]),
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
        # USG has admin-down (*down) and Virtual-if / Aux / 40GE
        sample_names = " ".join(i["name"] for i in interfaces["interfaces_sample"])
        self.assertTrue(
            "Eth-Trunk" in sample_names or "GigabitEthernet" in sample_names
        )


class TestParseHuaweiSwitchRegression(unittest.TestCase):
    def test_s12700e_fixture_still_parses(self) -> None:
        raw = _load_raw(_FIXTURES / "huawei_s12700e")
        parsed = parse_huawei_basic(raw)
        identity = parsed["identity"]
        self.assertIn("S12700", identity["model"] or identity["vrp_version"] or "")
        self.assertIsNotNone(identity["vrp_version"])
        self.assertTrue(identity["esns"])
        self.assertIsInstance(
            parsed["resources"]["cpu"]["system_cpu_usage_percent"], float
        )
        self.assertIsInstance(
            parsed["resources"]["memory"]["memory_using_percent"], float
        )
        self.assertGreater(parsed["interfaces"]["total"], 0)
        brief = parsed["interfaces"]
        self.assertIsInstance(brief["error_in_sum"], int)
        self.assertIsInstance(brief["error_out_sum"], int)
        self.assertGreaterEqual(brief["error_in_sum"], 0)
        self.assertGreaterEqual(brief["error_out_sum"], 0)

    def test_s5720_software_version_from_product_line(self) -> None:
        version = (_FIXTURES / "huawei_s5720" / "display_version.txt").read_text(
            encoding="utf-8"
        )
        parsed = parse_huawei_basic({"version": version, "esn": ""})
        # S5720 SoftWare line contains VRP — should still win / stay product-grade
        sw = parsed["identity"]["software_version"] or ""
        self.assertTrue("VRP" in sw or "V200R" in sw or "5.170" in sw, msg=sw)


class TestInterfaceErrorColumns(unittest.TestCase):
    def test_sums_named_columns_and_keeps_up_down(self) -> None:
        text = (
            "Interface PHY Protocol InUti OutUti inErrors outErrors\n"
            "GE1/0/1 up up 0% 1% 3 4\n"
            "GE1/0/2 down down 0% 0% 10 1\n"
        )
        interfaces = parse_huawei_basic({"interface_brief": text})["interfaces"]
        self.assertEqual(interfaces["up"], 1)
        self.assertEqual(interfaces["down"], 1)
        self.assertEqual(interfaces["error_in_sum"], 13)
        self.assertEqual(interfaces["error_out_sum"], 5)

    def test_eth_trunk_excluded_from_error_sums_only(self) -> None:
        text = (
            "Interface PHY Protocol InUti OutUti inErrors outErrors\n"
            "Eth-Trunk1 up up 0% 0% 5 0\n"
            "GE1/0/1 up up 0% 0% 5 0\n"
            "GE1/0/2 up up 0% 0% 0 2\n"
        )
        interfaces = parse_huawei_basic({"interface_brief": text})["interfaces"]
        self.assertEqual(interfaces["up"], 3)
        self.assertEqual(interfaces["error_in_sum"], 5)
        self.assertEqual(interfaces["error_out_sum"], 2)

    def test_missing_error_header_stays_null(self) -> None:
        text = "Interface PHY Protocol\nGE1/0/1 up up\n"
        interfaces = parse_huawei_basic({"interface_brief": text})["interfaces"]
        self.assertEqual(interfaces["up"], 1)
        self.assertIsNone(interfaces["error_in_sum"])
        self.assertIsNone(interfaces["error_out_sum"])


class TestInventorySshKey(unittest.TestCase):
    def test_missing_ssh_key_raises_inventory_error(self) -> None:
        with self.assertRaises(InventoryError) as ctx:
            resolve_device_ssh_key(
                {
                    "id": "dev-missing-key",
                    "management_ip": "10.0.0.1",
                    "username": "nmclaw",
                    "vendor": "Huawei",
                    "ssh_port": 22,
                }
            )
        self.assertIn("ssh_key", str(ctx.exception))

    def test_path_like_ssh_key_rejected(self) -> None:
        with self.assertRaises(InventoryError) as ctx:
            resolve_device_ssh_key(
                {"id": "dev-x", "ssh_key": r"C:\Users\x\.ssh\nmclaw_rsa"}
            )
        self.assertIn("filename only", str(ctx.exception).lower())

    def test_dev07_inventory_ssh_key_is_filename(self) -> None:
        inv_path = _ROOT / "docs" / "device-inventory.json"
        devices = json.loads(inv_path.read_text(encoding="utf-8"))
        dev07 = next(d for d in devices if d.get("id") == "dev-07")
        key = dev07.get("ssh_key")
        self.assertIsInstance(key, str)
        self.assertTrue(key)
        self.assertNotIn("/", key)
        self.assertNotIn("\\", key)
        # Must resolve under ~/.ssh when the private key file exists
        with mock.patch("aion.inventory.Path.is_file", return_value=True):
            resolved = resolve_device_ssh_key(dev07)
        self.assertEqual(resolved.name, key)
        self.assertEqual(resolved.parent, Path.home() / ".ssh")


if __name__ == "__main__":
    unittest.main()
