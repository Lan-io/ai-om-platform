"""R1 vendor plugin registry: lookup, parse dispatch, unknown vendor/type."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.collect import _parse_outputs, profile_skip_reason  # noqa: E402
from aion.parsers.dptech_basic import parse_dptech_basic  # noqa: E402
from aion.parsers.h3c_basic import parse_h3c_basic  # noqa: E402
from aion.parsers.huawei_basic import parse_huawei_basic  # noqa: E402
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402
from aion.profiles.basic import get_basic_commands, supports_basic_profile  # noqa: E402
from aion.profiles.standard import (  # noqa: E402
    get_standard_commands,
    supports_standard_profile,
)
from aion.vendors import REGISTRY, PluginRegistry, get_plugin  # noqa: E402
from aion.vendors.dptech import DPtechPlugin  # noqa: E402
from aion.vendors.h3c import H3CPlugin  # noqa: E402
from aion.vendors.huawei import HuaweiPlugin  # noqa: E402


def _device(
    vendor: str,
    *,
    device_type: str = "switch",
    enabled: bool = True,
    ssh_key: str = "nmclaw_rsa",
) -> dict:
    return {
        "id": "dev-x",
        "hostname": "host",
        "management_ip": "10.0.0.1",
        "vendor": vendor,
        "device_type": device_type,
        "enabled": enabled,
        "ssh_key": ssh_key,
        "username": "nmclaw",
        "ssh_port": 22,
    }


class TestRegistryLookup(unittest.TestCase):
    def test_builtin_vendors_registered_once(self) -> None:
        self.assertEqual(REGISTRY.names(), ("Huawei", "H3C", "DPtech"))
        self.assertIsInstance(get_plugin("Huawei"), HuaweiPlugin)
        self.assertIsInstance(get_plugin("H3C"), H3CPlugin)
        self.assertIsInstance(get_plugin("DPtech"), DPtechPlugin)

    def test_unknown_vendor_is_none(self) -> None:
        self.assertIsNone(get_plugin("Cisco"))
        self.assertIsNone(get_plugin("huawei"))
        self.assertIsNone(get_plugin(""))

    def test_duplicate_register_rejected(self) -> None:
        scratch = PluginRegistry()
        scratch.register(HuaweiPlugin())
        with self.assertRaises(ValueError) as ctx:
            scratch.register(HuaweiPlugin())
        self.assertIn("duplicate", str(ctx.exception))


class TestSupportsAndCommands(unittest.TestCase):
    def test_facades_match_plugin_tables(self) -> None:
        for vendor in ("Huawei", "H3C"):
            plugin = get_plugin(vendor)
            assert plugin is not None
            self.assertEqual(
                [c.command for c in get_basic_commands(vendor)],
                [c.command for c in plugin.commands("basic")],
            )
            self.assertEqual(
                [c.command for c in get_standard_commands(vendor)],
                [c.command for c in plugin.commands("standard")],
            )

    def test_dptech_type_fork_unchanged(self) -> None:
        plugin = get_plugin("DPtech")
        assert plugin is not None
        self.assertTrue(supports_basic_profile("DPtech"))
        self.assertTrue(supports_standard_profile("DPtech", "switch"))
        self.assertTrue(supports_standard_profile("DPtech", "loadbalancer"))
        self.assertFalse(supports_standard_profile("DPtech"))
        self.assertFalse(supports_standard_profile("DPtech", "firewall"))
        lb = get_basic_commands("DPtech", "loadbalancer")
        sw = get_basic_commands("DPtech", "switch")
        self.assertNotIn("show interface status", [c.command for c in lb])
        self.assertIn("show interface status", [c.command for c in sw])
        self.assertEqual(
            [c.command for c in get_standard_commands("DPtech", "switch")],
            [c.command for c in plugin.commands("standard", "switch")],
        )
        self.assertEqual(
            [c.command for c in get_standard_commands("DPtech", "loadbalancer")],
            [c.command for c in plugin.commands("standard", "loadbalancer")],
        )

    def test_unknown_vendor_rejected(self) -> None:
        self.assertFalse(supports_basic_profile("Cisco"))
        self.assertFalse(supports_standard_profile("Cisco"))
        with self.assertRaises(ValueError) as basic_ctx:
            get_basic_commands("Cisco")
        self.assertIn("vendor='Cisco'", str(basic_ctx.exception))
        with self.assertRaises(ValueError) as std_ctx:
            get_standard_commands("Cisco")
        self.assertIn("vendor='Cisco'", str(std_ctx.exception))
        self.assertIn("Huawei, H3C, DPtech", str(std_ctx.exception))

    def test_unknown_dptech_type_rejected(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            get_standard_commands("DPtech", "firewall")
        self.assertIn("vendor='DPtech'", str(ctx.exception))
        self.assertIn("device_type='firewall'", str(ctx.exception))
        with self.assertRaises(ValueError) as ctx_none:
            get_standard_commands("DPtech")
        self.assertIn("device_type=None", str(ctx_none.exception))


class TestParseDispatch(unittest.TestCase):
    def test_parse_outputs_uses_plugin(self) -> None:
        empty: dict[str, str] = {}
        huawei_basic = _parse_outputs("basic", "Huawei", empty)
        self.assertEqual(set(huawei_basic), set(parse_huawei_basic(empty)))
        self.assertIn("identity", huawei_basic)
        huawei_std = _parse_outputs("standard", "Huawei", empty)
        self.assertEqual(set(huawei_std), set(parse_huawei_standard(empty)))
        self.assertIn("alarms", huawei_std)
        self.assertEqual(set(_parse_outputs("basic", "H3C", empty)), set(parse_h3c_basic(empty)))
        self.assertEqual(
            set(_parse_outputs("basic", "DPtech", empty)),
            set(parse_dptech_basic(empty)),
        )
        self.assertEqual(_parse_outputs("basic", "Cisco", empty), {})


class TestCollectSkipViaRegistry(unittest.TestCase):
    def test_unknown_vendor_and_dptech_type(self) -> None:
        self.assertIn(
            "vendor='Cisco'",
            profile_skip_reason(_device("Cisco"), "basic") or "",
        )
        self.assertIn(
            "vendor='Cisco'",
            profile_skip_reason(_device("Cisco"), "standard") or "",
        )
        reason = profile_skip_reason(_device("DPtech", device_type="firewall"), "standard")
        self.assertIn("DPtech", reason or "")
        self.assertIn("firewall", reason or "")
        self.assertIsNone(profile_skip_reason(_device("Huawei"), "standard"))


if __name__ == "__main__":
    unittest.main()
