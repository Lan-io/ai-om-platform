"""LAN-154: planned command table is the H3C alarm chain.

Baselines in ``tests/fixtures/*/standard_parse_baseline.json`` were produced
on main ``bbd52fb`` by ``plugin.parse("standard", ...)`` before this seam
changed. ``datetime.now`` in ``aion.parsers._common`` is frozen at
2026-10-27 12:00+08, and ``astimezone()`` without a timezone returns that
same instant. Six fixtures call the fallback because they have no parseable
device clock. A second frozen instant produced the same JSON, so no stored
field depends on the clock.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import aion.parsers._common as _common  # noqa: E402
from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.load_day import collect_parse_warnings  # noqa: E402
from aion.profiles.basic import CollectCommand  # noqa: E402
from aion.profiles.standard import get_standard_commands  # noqa: E402
from aion.vendors import get_plugin  # noqa: E402
from aion.vendors.h3c import H3CPlugin  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_DAY = date(2026, 10, 22)
_FIXED = datetime(2026, 10, 27, 12, 0, tzinfo=timezone(timedelta(hours=8)))
_REAL_DATETIME = _common.datetime
_REJECT_ERROR = "% Unrecognized command found at '^' position."
_EI_MODEL = "S5120-28C-EI"


class _FrozenDateTime(_REAL_DATETIME):
    @classmethod
    def now(cls, tz: timezone | None = None) -> datetime:
        clock = cls(2026, 10, 27, 12, 0, tzinfo=timezone(timedelta(hours=8)))
        if tz is None:
            return clock
        return _REAL_DATETIME.astimezone(clock, tz)

    def astimezone(self, tz: timezone | None = None) -> datetime:
        if tz is None:
            return self
        return _REAL_DATETIME.astimezone(self, tz)


def _read(folder: Path, name: str) -> str:
    path = folder / name
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _load_huawei_s12700e(folder: Path) -> dict[str, str]:
    return {
        "device": _read(folder, "device.txt"),
        "css_status": _read(folder, "stack.txt"),
        "power": _read(folder, "power.txt"),
        "fan": _read(folder, "fan.txt"),
        "temperature": _read(folder, "environment.txt"),
        "health": _read(folder, "health.txt"),
        "alarm_active": _read(folder, "alarm_active.txt"),
        "trapbuffer": _read(folder, "trapbuffer.txt"),
        "logbuffer": _read(folder, "logbuffer.txt"),
        "clock": _read(folder, "clock.txt"),
        "ntp": _read(folder, "ntp.txt"),
    }


def _load_huawei_s5720(folder: Path) -> dict[str, str]:
    return {
        "device": _read(folder, "device.txt"),
        "stack": _read(folder, "stack.txt"),
        "power": _read(folder, "power.txt"),
        "fan": _read(folder, "fan.txt"),
        "temperature": _read(folder, "environment.txt"),
        "alarm_active": _read(folder, "alarm_active.txt"),
        "trapbuffer": _read(folder, "trapbuffer.txt"),
        "logbuffer": _read(folder, "logbuffer.txt"),
        "clock": _read(folder, "clock.txt"),
        "ntp": _read(folder, "ntp.txt"),
    }


def _load_h3c_s10506(folder: Path) -> dict[str, str]:
    return {
        "device": _read(folder, "device.txt"),
        "irf_configuration": _read(folder, "irf.txt"),
        "power": _read(folder, "power.txt"),
        "fan": _read(folder, "fan.txt"),
        "environment": _read(folder, "environment.txt"),
        "alarm": _read(folder, "alarm.txt"),
        "logbuffer": _read(folder, "logbuffer.txt"),
        "clock": _read(folder, "clock.txt"),
        "ntp": _read(folder, "ntp.txt"),
    }


def _load_dptech_lsw(folder: Path) -> dict[str, str]:
    return {
        "device": _read(folder, "device.txt"),
        "stack": _read(folder, "stack.txt"),
        "power": _read(folder, "power.txt"),
        "fan": _read(folder, "fan.txt"),
        "environment": _read(folder, "environment.txt"),
        "log": _read(folder, "log.txt"),
        "clock": _read(folder, "clock.txt"),
        "ntp": _read(folder, "ntp.txt"),
    }


def _load_dptech_adx(folder: Path) -> dict[str, str]:
    return {
        "device": _read(folder, "device.txt"),
        "ha": _read(folder, "ha.txt"),
        "ha_config": _read(folder, "ha_config.txt"),
        "power": _read(folder, "power.txt"),
        "fan": _read(folder, "fan.txt"),
        "environment": _read(folder, "environment.txt"),
        "log": _read(folder, "log.txt"),
        "clock": _read(folder, "clock.txt"),
        "ntp": _read(folder, "ntp.txt"),
    }


def _load_present_txt(folder: Path) -> dict[str, str]:
    return {
        path.stem: path.read_text(encoding="utf-8")
        for path in sorted(folder.glob("*.txt"))
    }


# folder, vendor, model, device_type, software, loader.
# model and device_type come from the fixture note or the inventory row for
# that model. software is None: these standard captures have no identity
# software_version, and the inventory does not store one.
_CASES: tuple[
    tuple[str, str, str, str, str | None, Callable[[Path], dict[str, str]]],
    ...,
] = (
    ("dptech_adx3000_standard", "DPtech", "ADX3000-TS-XI", "loadbalancer", None, _load_dptech_adx),
    ("dptech_lsw6600_standard", "DPtech", "LSW6600-24XGS2CQ", "switch", None, _load_dptech_lsw),
    ("h3c_s10506_standard", "H3C", "S10506", "switch", None, _load_h3c_s10506),
    ("h3c_s5120ei_standard", "H3C", "S5120-28C-EI", "switch", None, _load_present_txt),
    ("h3c_s5120si_standard", "H3C", "S5120-52P-SI", "switch", None, _load_present_txt),
    ("h3c_s5130s_standard", "H3C", "S5130S-52S-HI", "switch", None, _load_present_txt),
    ("h3c_s9810_standard", "H3C", "S9810", "switch", None, _load_present_txt),
    ("huawei_ac6005_standard", "Huawei", "AC6005-8-PWR", "wlc", None, _load_present_txt),
    ("huawei_s12700e_standard", "Huawei", "S12700E-8", "switch", None, _load_huawei_s12700e),
    ("huawei_s5720_standard", "Huawei", "S5720", "switch", None, _load_huawei_s5720),
    ("huawei_usg9560_standard", "Huawei", "USG9560", "firewall", None, _load_present_txt),
)


def _json_value(payload: object) -> object:
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _meta(commands: list[dict[str, Any]]) -> dict[str, Any]:
    return {"profile": "standard", "success": True, "commands": commands}


def _cmd(name: str, *, ok: bool, error: str = "") -> dict[str, Any]:
    row: dict[str, Any] = {"name": name, "ok": ok, "bytes": 40, "nonblank": True}
    if error:
        row["error"] = error
    return row


def _root_with(
    case: unittest.TestCase,
    device_id: str,
    alarms: dict[str, Any],
    meta: dict[str, Any],
) -> Path:
    root = Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, root, ignore_errors=True)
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
    _write_json(day / "config_backup.json", {"collected": True})
    _write_json(day / "alarms.json", alarms)
    _write_json(day / "meta_standard.json", meta)
    return root


def _warnings(root: Path, device_id: str) -> list[dict[str, Any]]:
    rows = collect_parse_warnings(load_day(_DAY, root=root))
    return [row for row in rows if row.get("device_id") == device_id]


def _analyze(root: Path) -> dict[str, Any]:
    snapshot = load_day(_DAY, root=root)
    analysis = analyze_day(snapshot)
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    return analysis


class TestStandardParseBaseline(unittest.TestCase):
    def test_planned_table_and_omitted_commands_match_the_baseline(self) -> None:
        self.assertEqual(_FIXED.isoformat(), "2026-10-27T12:00:00+08:00")
        _common.datetime = _FrozenDateTime
        try:
            for folder_name, vendor, model, device_type, software, loader in _CASES:
                with self.subTest(folder=folder_name):
                    folder = _FIXTURES / folder_name
                    raw = loader(folder)
                    plugin = get_plugin(vendor)
                    self.assertIsNotNone(plugin)
                    assert plugin is not None
                    baseline = json.loads(
                        (folder / "standard_parse_baseline.json").read_text(encoding="utf-8")
                    )
                    table = get_standard_commands(
                        vendor,
                        device_type,
                        model=model,
                        software=software,
                    )
                    omitted = plugin.parse(
                        "standard", raw, model=model, software=software
                    )
                    planned = plugin.parse(
                        "standard",
                        raw,
                        model=model,
                        software=software,
                        commands=table,
                    )
                    self.assertEqual(_json_value(omitted), baseline)
                    self.assertEqual(_json_value(planned), baseline)
        finally:
            _common.datetime = _REAL_DATETIME


class TestAlarmChainOrder(unittest.TestCase):
    def test_chain_follows_the_planned_table_order(self) -> None:
        def row(name: str, section: str = "alarms") -> CollectCommand:
            return CollectCommand(
                name=name,
                command=f"display {name}",
                required=False,
                section=section,
            )

        forward = [row("alarm"), row("logbuffer", "logs"), row("alarm_next")]
        backward = [row("alarm_next"), row("logbuffer", "logs"), row("alarm")]
        plugin = H3CPlugin()
        ahead = plugin.parse("standard", {}, commands=forward)["alarms"]
        behind = plugin.parse("standard", {}, commands=backward)["alarms"]
        self.assertEqual(ahead["inputs"]["alarms"], ["alarm", "alarm_next"])
        self.assertEqual(behind["inputs"]["alarms"], ["alarm_next", "alarm"])
        self.assertNotIn("logbuffer", ahead["inputs"]["alarms"])


class TestRejectedAlarmStaysUnevaluated(unittest.TestCase):
    def _assert_unevaluated(self, alarms: dict[str, Any]) -> None:
        self.assertEqual(alarms["alarm_outcome"], "unevaluated")
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        root = _root_with(
            self,
            "lab-ei",
            alarms,
            _meta([_cmd("alarm", ok=False, error=_REJECT_ERROR)]),
        )
        failed = [row for row in _warnings(root, "lab-ei") if row["code"] == "command_failed"]
        self.assertEqual(len(failed), 1, _warnings(root, "lab-ei"))
        self.assertIn("alarm", failed[0]["message"])
        self.assertIn("未评估", failed[0]["message"])
        analysis = _analyze(root)
        self.assertEqual(analysis["health_score"], 100)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")

    def test_rejected_alarm_absent_from_raw_stays_on_the_chain(self) -> None:
        raw: dict[str, str] = {}
        table = get_standard_commands("H3C", model=_EI_MODEL)
        self.assertIn("alarm", [command.name for command in table])
        planned = H3CPlugin().parse(
            "standard",
            raw,
            model=_EI_MODEL,
            software=None,
            commands=table,
        )["alarms"]
        omitted = H3CPlugin().parse(
            "standard",
            raw,
            model=_EI_MODEL,
            software=None,
        )["alarms"]
        self._assert_unevaluated(planned)
        self._assert_unevaluated(omitted)

    def test_table_without_alarm_rows_does_not_fall_back_to_candidates(self) -> None:
        table = [
            command
            for command in get_standard_commands("H3C", model=_EI_MODEL)
            if command.section != "alarms"
        ]
        self.assertTrue(table)
        self.assertNotIn("alarm", [command.name for command in table])
        alarms = H3CPlugin().parse(
            "standard",
            {},
            model=_EI_MODEL,
            software=None,
            commands=table,
        )["alarms"]
        self.assertEqual(alarms["alarm_outcome"], "unevaluated")
        self.assertEqual(alarms["inputs"]["alarms"], [])
        # An empty chain must still reach the daily report as unevaluated.
        root = _root_with(self, "lab-ei", alarms, _meta([_cmd("logbuffer", ok=True)]))
        warnings = _warnings(root, "lab-ei")
        failed = [row for row in warnings if row["code"] == "command_failed"]
        self.assertEqual(len(failed), 1, warnings)
        self.assertIn("未评估", failed[0]["message"])
        self.assertIn("不得当作正常", failed[0]["message"])
        analysis = _analyze(root)
        self.assertEqual(analysis["health_score"], 100)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")


if __name__ == "__main__":
    unittest.main()
