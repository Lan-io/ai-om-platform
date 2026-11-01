"""LAN-146: port-down group text must not wear the first port's count.

Synthetic logs only. Counts follow the uneven shapes from the 2026-10-20
diagnosis (first port is not the max; ports in one group differ; one port
occurs once; one group is a single port). Those numbers are not constants
in the implementation.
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


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _inventory_row(device_id: str, hostname: str, ip: str) -> dict:
    return {
        "id": device_id,
        "hostname": hostname,
        "management_ip": ip,
        "vendor": "Huawei",
        "role": "access",
        "device_type": "switch",
        "enabled": True,
        "tags": [],
    }


def _down_lines(hostname: str, port: str, count: int) -> list[str]:
    lines: list[str] = []
    for index in range(count):
        hour = 8 + (index // 60)
        minute = index % 60
        lines.append(
            f"Aug 18 2026 {hour:02d}:{minute:02d}:00+08:00 {hostname} "
            f"Interface {port} has turned into DOWN state."
        )
    return lines


def _plant_device(
    root: Path,
    day: str,
    device_id: str,
    hostname: str,
    counts: list[tuple[str, int]],
) -> None:
    lines: list[str] = []
    for port, count in counts:
        lines.extend(_down_lines(hostname, port, count))
    day_dir = root / "data" / day / device_id
    _write_json(day_dir / "identity.json", {"hostname": hostname})
    _write_json(day_dir / "config_backup.json", {"collected": True})
    _write_json(
        day_dir / "alarms.json",
        {
            "active_count": 0,
            "active_sample": [],
            "recent_log_sample": lines,
        },
    )


def _port_risk(analysis: dict, hostname: str) -> dict:
    rows = [
        row
        for row in analysis["risks"]
        if row.get("hostname") == hostname and row.get("code") == "alarm_port_down"
    ]
    if len(rows) != 1:
        raise AssertionError(f"{hostname} port-down rows: {len(rows)}")
    return rows[0]


class TestLan146PortDownWording(unittest.TestCase):
    def test_group_summary_and_lines_keep_one_deduction(self) -> None:
        # First count is not the max. One port in the group occurs once.
        group_a = [
            ("GigabitEthernet0/0/29", 6),
            ("GigabitEthernet0/0/45", 2),
            ("GigabitEthernet0/0/40", 18),
            ("GigabitEthernet0/0/11", 1),
        ]
        # Six ports, first count is 2, max is 18, last two differ.
        group_b = [
            ("GigabitEthernet0/0/40", 2),
            ("GigabitEthernet0/0/29", 18),
            ("GigabitEthernet0/0/42", 2),
            ("GigabitEthernet0/0/41", 2),
            ("GigabitEthernet0/0/33", 2),
            ("GigabitEthernet0/0/30", 10),
        ]
        once = [("GigabitEthernet0/0/8", 1)]
        single = [("GigabitEthernet0/0/9", 4)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("sw-a", "SW-A", "192.0.2.21"),
                    _inventory_row("sw-b", "SW-B", "192.0.2.22"),
                    _inventory_row("sw-once", "SW-ONCE", "192.0.2.23"),
                    _inventory_row("sw-one", "SW-ONE", "192.0.2.24"),
                ],
            )
            _plant_device(root, "2026-10-20", "sw-a", "SW-A", group_a)
            _plant_device(root, "2026-10-20", "sw-b", "SW-B", group_b)
            _plant_device(root, "2026-10-20", "sw-once", "SW-ONCE", once)
            _plant_device(root, "2026-10-20", "sw-one", "SW-ONE", single)
            analysis = analyze_day(load_day(date(2026, 10, 20), root=root))

        self._assert_multi(analysis, "SW-A", group_a)
        self._assert_multi(analysis, "SW-B", group_b)
        self._assert_single(analysis, "SW-ONCE", "GigabitEthernet0/0/8", 1)
        self._assert_single(analysis, "SW-ONE", "GigabitEthernet0/0/9", 4)
        downs = [row for row in analysis["risks"] if row["code"] == "alarm_port_down"]
        self.assertEqual(len(downs), 4)
        self.assertTrue(all(row["severity"] == "P2" and row["deduction"] == 3 for row in downs))
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 12)

    def _assert_multi(self, analysis: dict, hostname: str, counts: list[tuple[str, int]]) -> None:
        row = _port_risk(analysis, hostname)
        problem = str(row["problem"])
        total = sum(count for _, count in counts)
        first_count = counts[0][1]
        max_count = max(count for _, count in counts)
        self.assertNotEqual(first_count, total)
        self.assertNotEqual(first_count, max_count)
        self.assertIn(f"{len(counts)} 个端口共 {total} 次", problem)
        self.assertNotIn(f"当日 {first_count} 次", problem)
        self.assertNotIn(f"共 {first_count} 次", problem)
        self.assertNotIn(f"共 {max_count} 次", problem)
        shown = counts[:4]
        for port, count in shown:
            self.assertIn(f"{port}×{count}", problem)
        if len(counts) > 4:
            self.assertIn("等", problem)
            for port, _count in counts[4:]:
                self.assertNotIn(port, problem)
        self.assertEqual(row["repeat_count"], max_count)
        self.assertEqual(row["sample_count"], total)
        self.assertEqual(
            [(item["port"], item["repeat_count"]) for item in row["port_repeats"]],
            counts,
        )
        lines = [
            item
            for item in analysis["alarm_lines"]
            if item.get("hostname") == hostname and item.get("code") == "alarm_port_down"
        ]
        self.assertEqual(len(lines), len(counts))
        for port, count in counts:
            matched = [item for item in lines if port in str(item.get("sample") or "")]
            self.assertEqual(len(matched), 1, port)
            self.assertEqual(matched[0]["repeat_count"], count)

    def _assert_single(self, analysis: dict, hostname: str, port: str, count: int) -> None:
        row = _port_risk(analysis, hostname)
        problem = str(row["problem"])
        self.assertIn(port, problem)
        self.assertNotIn("个端口共", problem)
        self.assertNotIn("次数见明细", problem)
        self.assertEqual(row["deduction"], 3)
        self.assertEqual(row["sample_count"], count)
        self.assertEqual(row["repeat_count"], count)
        self.assertEqual(row["ports"], [port])
        if count == 1:
            self.assertNotIn("当日", problem)
        else:
            self.assertIn(f"当日 {count} 次 up/down", problem)
        lines = [
            item
            for item in analysis["alarm_lines"]
            if item.get("hostname") == hostname and item.get("code") == "alarm_port_down"
        ]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["repeat_count"], count)

    def test_trend_rows_use_each_ports_own_count(self) -> None:
        continuing = [
            ("GigabitEthernet0/0/29", 6),
            ("GigabitEthernet0/0/45", 2),
            ("GigabitEthernet0/0/40", 18),
            ("GigabitEthernet0/0/11", 1),
        ]
        fresh = [
            ("GigabitEthernet0/0/40", 2),
            ("GigabitEthernet0/0/29", 18),
            ("GigabitEthernet0/0/42", 2),
            ("GigabitEthernet0/0/41", 2),
            ("GigabitEthernet0/0/33", 2),
            ("GigabitEthernet0/0/30", 10),
        ]
        gone = [("GigabitEthernet0/0/7", 1)]
        alone = [("GigabitEthernet0/0/9", 4)]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [
                    _inventory_row("sw-a", "SW-A", "192.0.2.21"),
                    _inventory_row("sw-b", "SW-B", "192.0.2.22"),
                    _inventory_row("sw-gone", "SW-GONE", "192.0.2.25"),
                    _inventory_row("sw-one", "SW-ONE", "192.0.2.24"),
                ],
            )
            _plant_device(root, "2026-10-19", "sw-a", "SW-A", continuing)
            _plant_device(root, "2026-10-19", "sw-gone", "SW-GONE", gone)
            yesterday = analyze_day(load_day(date(2026, 10, 19), root=root))
            _write_json(root / "reports" / "2026-10-19" / "analysis.json", yesterday)
            _plant_device(root, "2026-10-20", "sw-a", "SW-A", continuing)
            _plant_device(root, "2026-10-20", "sw-b", "SW-B", fresh)
            _plant_device(root, "2026-10-20", "sw-one", "SW-ONE", alone)
            analysis = analyze_day(load_day(date(2026, 10, 20), root=root))

        self._assert_trend_ports(analysis["trend"]["continuing"], "SW-A", continuing, "continuing")
        self._assert_trend_ports(analysis["trend"]["new"], "SW-B", fresh, "new")
        self._assert_trend_ports(analysis["trend"]["new"], "SW-ONE", alone, "new")
        self._assert_trend_ports(analysis["trend"]["resolved"], "SW-GONE", gone, "resolved")
        group = _port_risk(analysis, "SW-A")
        for row in analysis["trend"]["continuing"]:
            if row.get("hostname") != "SW-A":
                continue
            self.assertNotIn("个端口共", row["problem"])
            self.assertNotEqual(row["problem"], group["problem"])

    def _assert_trend_ports(
        self,
        rows: list[dict],
        hostname: str,
        counts: list[tuple[str, int]],
        status: str,
    ) -> None:
        mine = [row for row in rows if row.get("hostname") == hostname]
        expected = {port: count for port, count in counts}
        self.assertEqual({str(row.get("port")) for row in mine}, set(expected))
        self.assertEqual(len(mine), len(expected))
        for row in mine:
            port = str(row["port"])
            count = expected[port]
            problem = str(row["problem"])
            self.assertEqual(row["status"], status)
            self.assertEqual(row["code"], "alarm_port_down")
            self.assertIn(port, problem)
            self.assertIn(f"当日 {count} 次 up/down", problem)
            self.assertNotIn("个端口共", problem)
            self.assertNotIn("次数见明细", problem)
            for other in expected:
                if other != port:
                    self.assertNotIn(other, problem)

    def test_legacy_group_sentence_is_not_copied_onto_each_port(self) -> None:
        ports = [
            "GigabitEthernet0/0/29",
            "GigabitEthernet0/0/45",
            "GigabitEthernet0/0/40",
            "GigabitEthernet0/0/43",
            "GigabitEthernet0/0/38",
        ]
        misleading = (
            "端口近期 Down（当日 6 次 up/down），"
            "GigabitEthernet0/0/29、GigabitEthernet0/0/45、"
            "GigabitEthernet0/0/40、GigabitEthernet0/0/43 等"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_json(
                root / "docs" / "device-inventory.json",
                [_inventory_row("sw-quiet", "SW-QUIET", "192.0.2.30")],
            )
            day_dir = root / "data" / "2026-10-20" / "sw-quiet"
            _write_json(day_dir / "identity.json", {"hostname": "SW-QUIET"})
            _write_json(day_dir / "config_backup.json", {"collected": True})
            _write_json(
                root / "reports" / "2026-10-19" / "analysis.json",
                {
                    "date": "2026-10-19",
                    "risks": [
                        {
                            "device_id": "sw-old",
                            "hostname": "SW-OLD",
                            "management_ip": "192.0.2.31",
                            "vendor": "Huawei",
                            "role": "access",
                            "code": "alarm_port_down",
                            "severity": "P2",
                            "problem": misleading,
                            "port": ports[0],
                            "ports": ports,
                            "repeat_count": 18,
                            "sample_count": 30,
                            "deduction": 3,
                        }
                    ],
                    "inspected": [],
                },
            )
            analysis = analyze_day(load_day(date(2026, 10, 20), root=root))

        resolved = analysis["trend"]["resolved"]
        self.assertEqual(sorted(str(row.get("port")) for row in resolved), sorted(ports))
        for row in resolved:
            problem = str(row["problem"])
            port = str(row["port"])
            self.assertEqual(problem, f"端口近期 Down，{port}，次数见明细")
            self.assertNotIn("当日 6 次", problem)
            self.assertNotIn("当日 18 次", problem)
            self.assertNotIn("共 30", problem)
            for other in ports:
                if other != port:
                    self.assertNotIn(other, problem)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
