"""
Regression tests for DPtech basic profile: ADX load balancer + LSW switch.

Parser/profile helpers are driven against live fixtures (dev-03 ADX3000,
dev-05 LSW6600). Command selection is by vendor + device_type only —
never hostname/IP.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.parsers.dptech_basic import parse_dptech_basic  # noqa: E402
from aion.profiles.basic import get_basic_commands  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load_raw(device_dir: Path) -> dict[str, str]:
    mapping = {
        "version": "show_version.txt",
        "device_manuinfo": "show_device_manuinfo.txt",
        "cpu": "show_cpu-usage.txt",
        "memory": "show_memory.txt",
        "interface_brief": "show_ip_interface_brief.txt",
        "interface_status": "show_interface_status.txt",
    }
    out: dict[str, str] = {}
    for key, filename in mapping.items():
        path = device_dir / filename
        if path.is_file():
            out[key] = path.read_text(encoding="utf-8")
    return out


class TestDptechCommands(unittest.TestCase):
    def test_lb_keeps_shared_required_table(self) -> None:
        lb = get_basic_commands("DPtech", "loadbalancer")
        default = get_basic_commands("DPtech")
        self.assertEqual([c.command for c in lb], [c.command for c in default])
        required = {c.command for c in lb if c.required}
        self.assertEqual(
            required,
            {
                "show version",
                "show cpu-usage",
                "show memory",
                "show ip interface brief",
                "show running-config",
            },
        )
        self.assertNotIn("show interface status", [c.command for c in lb])

    def test_switch_adds_optional_interface_status(self) -> None:
        sw = get_basic_commands("DPtech", "switch")
        commands = [c.command for c in sw]
        self.assertIn("show ip interface brief", commands)
        self.assertIn("show interface status", commands)
        status = next(c for c in sw if c.command == "show interface status")
        self.assertFalse(status.required)
        # Required set unchanged vs LB — collect success still uses the same 5.
        required = {c.command for c in sw if c.required}
        self.assertEqual(
            required,
            {
                "show version",
                "show cpu-usage",
                "show memory",
                "show ip interface brief",
                "show running-config",
            },
        )

    def test_other_vendors_unchanged(self) -> None:
        huawei = [c.command for c in get_basic_commands("Huawei", "switch")]
        h3c = [c.command for c in get_basic_commands("H3C", "switch")]
        self.assertIn("display version", huawei)
        self.assertNotIn("show interface status", huawei)
        self.assertIn("display version", h3c)
        self.assertNotIn("show interface status", h3c)


class TestParseDptechAdx3000(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = _load_raw(_FIXTURES / "dptech_adx3000")
        assert "version" in cls.raw, "missing ADX version fixture"

    def test_identity(self) -> None:
        identity = parse_dptech_basic(self.raw)["identity"]
        self.assertIn("ADX3000", identity["model"] or "")
        self.assertTrue(identity["software_version"])
        self.assertTrue(identity["conplat_version"])
        self.assertIsNotNone(identity["uptime"])
        self.assertTrue(identity["serial_numbers"])
        self.assertEqual(identity["serial_number"], identity["serial_numbers"][0])

    def test_resources(self) -> None:
        parsed = parse_dptech_basic(self.raw)
        cpu = parsed["resources"]["cpu"]
        mem = parsed["resources"]["memory"]
        self.assertIsInstance(cpu["system_cpu_usage_percent"], float)
        self.assertGreaterEqual(cpu["system_cpu_usage_percent"], 0.0)
        self.assertIsInstance(mem["memory_using_percent"], float)
        self.assertIsNotNone(mem["total"])

    def test_interfaces_from_ip_brief(self) -> None:
        interfaces = parse_dptech_basic(self.raw)["interfaces"]
        self.assertGreater(interfaces["total"], 10)
        self.assertEqual(
            interfaces["total"],
            interfaces["up"]
            + interfaces["down"]
            + interfaces["admin_down"]
            + interfaces["other"],
        )
        names = " ".join(i["name"] for i in interfaces["interfaces_sample"])
        self.assertIn("bond", names)
        self.assertIn("vlan-if", names)


class TestParseDptechLsw6600(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = _load_raw(_FIXTURES / "dptech_lsw6600")
        assert "version" in cls.raw, "missing LSW version fixture"
        assert "interface_status" in cls.raw, "missing LSW interface status fixture"

    def test_identity_stack(self) -> None:
        identity = parse_dptech_basic(self.raw)["identity"]
        self.assertIn("LSW6600", identity["model"] or "")
        self.assertEqual(identity["software_release"], "S511C013D062")
        self.assertEqual(identity["conplat_version"], "V100R006B01D062")
        self.assertIsNotNone(identity["uptime"])
        # VSM stack: chassis 0 + chassis 1 serials
        self.assertGreaterEqual(len(identity["serial_numbers"]), 2)
        self.assertIn("02051849P239000006", identity["serial_numbers"])
        self.assertIn("02051849P239000008", identity["serial_numbers"])

    def test_cpu_usage_is_percent_form(self) -> None:
        cpu = parse_dptech_basic(self.raw)["resources"]["cpu"]
        self.assertEqual(cpu["system_cpu_usage_percent"], 1.0)
        self.assertIn("CPU usage is", cpu["raw_summary"] or "")

    def test_memory(self) -> None:
        mem = parse_dptech_basic(self.raw)["resources"]["memory"]
        self.assertEqual(mem["memory_using_percent"], 27.0)
        self.assertIn("2097152", mem["total"] or "")

    def test_interfaces_prefer_status_table(self) -> None:
        interfaces = parse_dptech_basic(self.raw)["interfaces"]
        self.assertEqual(interfaces["total"], 54)
        self.assertEqual(interfaces["up"], 24)
        self.assertEqual(interfaces["down"], 30)
        self.assertEqual(interfaces["admin_down"], 0)
        names = " ".join(i["name"] for i in interfaces["interfaces_sample"])
        self.assertIn("tengige", names)
        self.assertIn("hundredgige", names)
        self.assertIn("bond", names)

    def test_ip_brief_alone_still_parses_l3(self) -> None:
        raw = {
            k: v
            for k, v in self.raw.items()
            if k != "interface_status"
        }
        interfaces = parse_dptech_basic(raw)["interfaces"]
        self.assertEqual(interfaces["total"], 2)
        names = {i["name"] for i in interfaces["interfaces_sample"]}
        self.assertEqual(names, {"vlan-if1", "meth0_0"})


if __name__ == "__main__":
    unittest.main()
