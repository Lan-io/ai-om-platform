"""LAN-144 regressions. Drive shipped parsers and the daily analysis path.

The pre-fix behavior counted H3C brief legends as interfaces, and treated a
DPtech ciphertext re-encode as a configuration change.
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
from aion.parsers.h3c_basic import parse_h3c_basic  # noqa: E402


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_cfg(root: Path, day: str, device_id: str, text: str) -> None:
    path = root / "backups" / day / f"{device_id}.cfg"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _inspect_backup_pair(prev_cfg: str, today_cfg: str) -> tuple[dict, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _write_json(
            root / "docs" / "device-inventory.json",
            [
                {
                    "id": "dev-lb",
                    "hostname": "ADX-1",
                    "management_ip": "192.0.2.3",
                    "vendor": "DPtech",
                    "role": "access",
                    "device_type": "loadbalancer",
                    "enabled": True,
                    "tags": [],
                }
            ],
        )
        day_dir = root / "data" / "2026-04-02"
        _write_json(day_dir / "dev-lb" / "identity.json", {"hostname": "ADX-1"})
        _write_cfg(root, "2026-03-28", "dev-lb", prev_cfg)
        _write_cfg(root, "2026-04-02", "dev-lb", today_cfg)
        analysis = analyze_day(load_day(date(2026, 4, 2), root=root))
        return analysis["inspected"][0], analysis


_H3C_BRIEF = """\
Brief information on interfaces in route mode:
Link: ADM - administratively down; Stby - standby
Protocol: (s) - spoofing
Interface Link Protocol Primary IP Description
Vlan15 ADM DOWN 192.0.2.15
InLoop0 UP UP(s) --
Brief information on interfaces in bridge mode:
Link: ADM - administratively down; Stby - standby
Speed: (a) - auto
Duplex: (a)/A - auto; H - half; F - full
Speed or Duplex: (a)/A - auto; H - half; F - full
Type: A - access; T - trunk; H - hybrid
Interface Link Speed Duplex Type PVID
GE1/0/1 UP 100M(a) F(a) A 1
GE1/0/2 DOWN 100M(a) F(a) A 1
"""


class TestLan144H3cInterfaceBrief(unittest.TestCase):
    def test_second_section_legends_are_not_interfaces(self) -> None:
        interfaces = parse_h3c_basic({"interface_brief": _H3C_BRIEF})["interfaces"]
        names = [row["name"] for row in interfaces["interfaces_sample"]]
        self.assertEqual(interfaces["admin_down"], 1)
        self.assertEqual(interfaces["up"], 2)
        self.assertEqual(interfaces["down"], 1)
        self.assertEqual(interfaces["other"], 0)
        self.assertEqual(interfaces["total"], 4)
        self.assertEqual(names, ["Vlan15", "InLoop0", "GE1/0/1", "GE1/0/2"])
        self.assertEqual(
            [row["state"] for row in interfaces["interfaces_sample"]],
            ["admin_down", "up", "up", "down"],
        )


class TestLan144DptechCipher(unittest.TestCase):
    def test_at_cipher_reencode_and_preamble_are_unchanged(self) -> None:
        prev = (
            " Building configuration...\n"
            "Current configuration:\n"
            "!\n"
            "snmp-agent community %@%@abcWed$1$OLDTOKEN ro\n"
            " !\n"
            "interface tengige0_0_1\n"
        )
        today = (
            "Building configuration...\n"
            "Current configuration:\n"
            "!\n"
            "snmp-agent community %@%@zzzThu$8$NEWTOKEN ro\n"
            "!\n"
            "interface tengige0_0_1\n"
        )
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "unchanged")
        self.assertEqual(row["backup_change_summary"], "")
        self.assertEqual(analysis["counts"]["backup_changed"], 0)
        self.assertEqual(analysis["counts"]["backup_missing"], 0)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertFalse(
            any(item.get("code") == "backup_missing" for item in analysis["risks"])
        )

    def test_real_command_still_counts_beside_cipher_noise(self) -> None:
        prev = (
            "Building configuration...\n"
            "snmp-agent community %@%@abcWed$1$OLDTOKEN ro\n"
            "interface tengige0_0_1\n"
        )
        today = (
            " Building configuration...\n"
            "snmp-agent community %@%@zzzThu$8$NEWTOKEN ro\n"
            "interface tengige0_0_1\n"
            "ntp server 192.0.2.1\n"
        )
        row, analysis = _inspect_backup_pair(prev, today)
        self.assertEqual(row["backup_status"], "changed")
        self.assertIn("+1/-0", row["backup_change_summary"])
        self.assertEqual(analysis["counts"]["backup_changed"], 1)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertNotIn("%@%@", row["backup_change_summary"])
