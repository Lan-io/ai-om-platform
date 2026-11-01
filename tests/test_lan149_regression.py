"""LAN-149: series command chains for standard alarms and temperature.

USG9560 V500R001C60SPC500 replaces ``display temperature all`` with
``display temperature``. The row parser reads that sensor table. A
CPU/memory ``display health`` table is still not a temperature source.

H3C production models keep a single ``display alarm`` candidate. Release
2202 / 1513 / 6113 reject that command, and trapbuffer is not a current-alarm
source, so those warnings stay unevaluated. The candidate walker is covered
by a test-only series so a future verified fallback can be registered without
a device-id branch.
"""

from __future__ import annotations

import ast
import json
import sys
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.load_day import collect_parse_warnings  # noqa: E402
from aion.analysis.risk_engine import DEDUCTION_TEMP  # noqa: E402
from aion.collect import collect_one  # noqa: E402
from aion.parsers.h3c_standard import (  # noqa: E402
    H3C_ALARM_CANDIDATES,
    h3c_plumbed_inputs,
    h3c_supplied_alarm_names,
    parse_h3c_standard,
)
from aion.parsers.huawei_basic import parse_huawei_basic  # noqa: E402
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402
from aion.profiles.basic import get_basic_commands  # noqa: E402
from aion.profiles.capabilities import (  # noqa: E402
    SeriesCommand,
    SeriesProfile,
    series_profiles,
)
from aion.profiles.standard import get_standard_commands  # noqa: E402
from aion.vendors.h3c import H3CPlugin  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_DAY = date(2026, 10, 22)
_TZ = timezone(timedelta(hours=8))
_NOW = datetime(2026, 10, 22, 12, 0, tzinfo=_TZ)
_REJECT = "% Unrecognized command found at '^' position.\n"
_ALARM_ROW = "1      0     WARNING Temperature lower limit exceeded."
_ALARM_EXTRA = "2      0     INFO    Fan recovered."
_ALARM_TABLE = f"Slot   CPU   Level   Info\n{_ALARM_ROW}\n{_ALARM_EXTRA}\n"
_ALARM_ONE = f"Slot   CPU   Level   Info\n{_ALARM_ROW}\n"
_ALARM_HEADER = "Slot   CPU   Level   Info\n"
_NO_ALARM = "NO alarm\n"
_LOG_RECENT = "%Oct 21 14:00:00:000 2026 LABSW IFNET/5/LINK_UPDOWN: port up\n"
_LOG_OLD = "%Aug 01 08:00:00:000 2026 LABSW IFNET/5/LINK_UPDOWN: port down\n"
_LAB_MODEL = "LABSW"
_FALLBACK = "alarm_current"
# Sanitized 2026-10-22 S9810 ``display alarm``. Header plus one data row.
_S9810_ALARM = "h3c_s9810_standard"
_S9810_ALARM_TEXT = (
    "Chassis Slot   CPU   Level   Info \n"
    "\n"
    "\n"
    "2       -      -     ERROR   Chassis 2 power 4 is faulty.\n"
)
_S9810_ALARM_ROW = "2       -      -     ERROR   Chassis 2 power 4 is faulty."


def _read(folder: str, name: str) -> str:
    return (_FIXTURES / folder / name).read_text(encoding="utf-8")


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _temp_root() -> Path:
    return Path(tempfile.mkdtemp())


@contextmanager
def _lab_alarm_series() -> Iterator[None]:
    """Append one test-only H3C alarm candidate. Production profiles stay."""
    extra = SeriesProfile(
        vendor="H3C",
        series=(_LAB_MODEL,),
        section="alarms",
        verified_software="fixture",
        commands=(
            SeriesCommand(
                name=_FALLBACK,
                command="display alarm current",
                replaces=None,
            ),
        ),
    )
    original = series_profiles

    def _profiles() -> tuple[SeriesProfile, ...]:
        return (*original(), extra)

    with patch("aion.profiles.capabilities.series_profiles", _profiles):
        yield


@contextmanager
def _extra_series(*extra: SeriesProfile) -> Iterator[None]:
    """Append test-only series profiles. Production profiles stay."""
    original = series_profiles

    def _profiles() -> tuple[SeriesProfile, ...]:
        return (*original(), *extra)

    with patch("aion.profiles.capabilities.series_profiles", _profiles):
        yield


def _planned_alarm_names(commands: list[Any]) -> tuple[str, ...]:
    """Alarm-section names in planned-table order.

    The chain is not filtered by raw output or by command success.
    """
    return tuple(command.name for command in commands if command.section == "alarms")


def _h3c(
    outputs: dict[str, str],
    model: str | None = _LAB_MODEL,
    software: str | None = "fixture",
) -> dict[str, Any]:
    with _lab_alarm_series():
        table = get_standard_commands("H3C", model=model, software=software)
        return parse_h3c_standard(
            outputs,
            now=_NOW,
            alarm_names=_planned_alarm_names(table),
        )


def _alarms(outputs: dict[str, str], model: str | None = _LAB_MODEL) -> dict[str, Any]:
    return _h3c(outputs, model)["alarms"]


def _meta(commands: list[dict[str, Any]]) -> dict[str, Any]:
    return {"profile": "standard", "success": True, "commands": commands}


def _cmd(
    name: str,
    *,
    ok: bool,
    error: str = "",
    nonblank: bool = True,
    nbytes: int = 40,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "name": name,
        "ok": ok,
        "bytes": nbytes,
        "nonblank": nonblank,
    }
    if error:
        row["error"] = error
    return row


def _root_with(
    device_id: str,
    *,
    vendor: str,
    alarms: dict[str, Any] | None = None,
    environment: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
) -> Path:
    root = _temp_root()
    _write_json(
        root / "docs" / "device-inventory.json",
        [
            {
                "id": device_id,
                "hostname": f"HOST-{device_id}",
                "management_ip": "10.0.0.1",
                "vendor": vendor,
                "device_type": "switch",
                "role": "access",
                "enabled": True,
            }
        ],
    )
    day = root / "data" / _DAY.isoformat() / device_id
    _write_json(day / "config_backup.json", {"collected": True})
    if alarms is not None:
        _write_json(day / "alarms.json", alarms)
    if environment is not None:
        _write_json(day / "environment.json", environment)
    if meta is not None:
        _write_json(day / "meta_standard.json", meta)
    return root


def _warnings(root: Path, device_id: str) -> list[dict[str, Any]]:
    snapshot = load_day(_DAY, root=root)
    rows = collect_parse_warnings(snapshot)
    return [row for row in rows if row.get("device_id") == device_id]


def _analyze(root: Path) -> dict[str, Any]:
    snapshot = load_day(_DAY, root=root)
    analysis = analyze_day(snapshot)
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    return analysis


class TestSeriesCommandSelection(unittest.TestCase):
    def test_usg_replaces_temperature_command_only(self) -> None:
        generic = {c.name: c.command for c in get_standard_commands("Huawei", "switch")}
        verified = "5.160 (USG9560 V500R001C60SPC500)"
        usg = {
            c.name: c.command
            for c in get_standard_commands(
                "Huawei", "firewall", model="USG9560", software=verified
            )
        }
        self.assertEqual(generic["temperature"], "display temperature all")
        self.assertEqual(usg["temperature"], "display temperature")
        self.assertNotIn("display temperature all", usg.values())
        self.assertEqual(
            [c.command for c in get_standard_commands("Huawei", "firewall")],
            [c.command for c in get_standard_commands("Huawei", "switch")],
        )
        for model in (None, "", "S5720", "S12700E", "USG95600", "AC6005"):
            cmds = get_standard_commands(
                "Huawei", "firewall", model=model, software=verified
            )
            by_name = {c.name: c.command for c in cmds}
            self.assertEqual(by_name["temperature"], "display temperature all", model)
        for software in (None, "", "V500R001C60SPC600", "5.160", "V500R001C60SPC500EXTRA"):
            cmds = get_standard_commands("Huawei", "firewall", model="USG9560", software=software)
            by_name = {c.name: c.command for c in cmds}
            self.assertEqual(by_name["temperature"], "display temperature all", software)
        identity = parse_huawei_basic(
            {"version": _read("huawei_usg9560", "display_version.txt")}
        )["identity"]
        from_version = get_standard_commands(
            "Huawei",
            "firewall",
            model="USG9560",
            software=identity["software_version"],
        )
        self.assertEqual(
            {c.name: c.command for c in from_version}["temperature"],
            "display temperature",
        )
        spaced = get_standard_commands(
            "Huawei", model="Secospace USG9560", software=verified
        )
        self.assertEqual(
            {c.name: c.command for c in spaced}["temperature"],
            "display temperature",
        )
        lower = get_standard_commands("Huawei", model="usg9560", software=verified)
        self.assertEqual(
            {c.name: c.command for c in lower}["temperature"],
            "display temperature",
        )
        # The logical name stays ``temperature``; only the CLI string changes,
        # so the parser keeps declaring the same input. ``health`` shares the
        # temperature section and is not this row.
        self.assertEqual(
            tuple(
                command.name
                for command in get_standard_commands(
                    "Huawei", "firewall", model="USG9560", software=verified
                )
                if command.name == "temperature"
            ),
            ("temperature",),
        )

    def test_basic_ignores_model(self) -> None:
        for vendor in ("Huawei", "H3C", "DPtech"):
            plain = [c.command for c in get_basic_commands(vendor)]
            with_model = [c.command for c in get_basic_commands(vendor, model="USG9560")]
            self.assertEqual(plain, with_model, vendor)

    def test_h3c_production_alarm_stays_one_command(self) -> None:
        for model in (None, "S5120-28C-EI", "S5120-52P-SI", "S5130S-52S-HI", "S10506"):
            names = [c.command for c in get_standard_commands("H3C", model=model)]
            self.assertIn("display alarm", names, model)
            self.assertNotIn("display trapbuffer", names)
            self.assertNotIn("display trapbuffer size 50", names)
            self.assertEqual(names.count("display alarm"), 1)

    def test_lab_series_appends_fallback_without_replacing_alarm(self) -> None:
        with _lab_alarm_series():
            lab = {
                c.name: c.command
                for c in get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            }
            ungated = {
                c.name: c.command
                for c in get_standard_commands("H3C", model=_LAB_MODEL)
            }
            other = {
                c.name: c.command
                for c in get_standard_commands(
                    "H3C", model="S5130S-52S-HI", software="fixture"
                )
            }
        self.assertEqual(lab["alarm"], "display alarm")
        self.assertEqual(lab[_FALLBACK], "display alarm current")
        self.assertNotIn(_FALLBACK, ungated)
        self.assertNotIn(_FALLBACK, other)

    def test_parser_names_follow_the_collect_edit(self) -> None:
        replace = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="alarm_now",
                    command="display alarm now",
                    replaces="alarm",
                ),
            ),
        )
        append = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="alarm_extra",
                    command="display alarm extra",
                    replaces=None,
                ),
            ),
        )
        original = series_profiles

        def _profiles() -> tuple[SeriesProfile, ...]:
            return (*original(), replace, append)

        with patch("aion.profiles.capabilities.series_profiles", _profiles):
            selected = get_standard_commands(
                "H3C", model=_LAB_MODEL, software="fixture"
            )
            table = {c.name: c.command for c in selected}
            names = _planned_alarm_names(selected)
            without_software = _planned_alarm_names(
                get_standard_commands("H3C", model=_LAB_MODEL)
            )
            unregistered = _planned_alarm_names(
                get_standard_commands("H3C", model="S9999-NEW")
            )
        self.assertNotIn("alarm", table)
        self.assertEqual(table["alarm_now"], "display alarm now")
        self.assertEqual(table["alarm_extra"], "display alarm extra")
        self.assertEqual(names, ("alarm_now", "alarm_extra"))
        self.assertEqual(without_software, ("alarm",))
        self.assertEqual(unregistered, ("alarm",))
        # An empty declared alarm chain stays empty. The planned table with
        # its alarms rows removed is that chain, and the plugin must pass it
        # to the parser as empty instead of restoring the candidate names.
        bare = [
            command
            for command in get_standard_commands("H3C", model=_LAB_MODEL)
            if command.section != "alarms"
        ]
        empty = H3CPlugin().parse(
            "standard", {}, model=_LAB_MODEL, commands=bare
        )["alarms"]
        self.assertEqual(empty["inputs"]["alarms"], [])
        self.assertEqual(empty["alarm_outcome"], "unevaluated")

    def test_blank_verified_software_never_selects(self) -> None:
        blank = SeriesProfile(
            vendor="Huawei",
            series=("USG9560",),
            section="temperature",
            verified_software="",
            commands=(
                SeriesCommand(
                    name="temperature",
                    command="display temperature",
                    replaces="temperature",
                ),
            ),
        )

        def _profiles() -> tuple[SeriesProfile, ...]:
            return (blank,)

        verified = "5.160 (USG9560 V500R001C60SPC500)"
        with patch("aion.profiles.capabilities.series_profiles", _profiles):
            for software in (None, "", verified, "V500R001C60SPC500"):
                cmds = get_standard_commands(
                    "Huawei", "firewall", model="USG9560", software=software
                )
                self.assertEqual(
                    {c.name: c.command for c in cmds}["temperature"],
                    "display temperature all",
                    software,
                )

    def test_missing_replace_target_does_not_append(self) -> None:
        bad = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="alarm_now",
                    command="display alarm now",
                    replaces="alram",
                ),
                SeriesCommand(
                    name="alarm_env",
                    command="display environment",
                    replaces="environment",
                ),
            ),
        )
        plain = [
            (c.name, c.command)
            for c in get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
        ]
        with _extra_series(bad):
            edited = [
                (c.name, c.command)
                for c in get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            ]
            names = _planned_alarm_names(
                get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            )
        self.assertEqual(edited, plain)
        self.assertEqual(names, H3C_ALARM_CANDIDATES)
        self.assertNotIn("alarm_now", {name for name, _command in edited})
        self.assertNotIn("alarm_env", {name for name, _command in edited})
        self.assertEqual(
            dict(edited)["environment"],
            "display environment",
        )

    def test_cross_section_replace_cannot_drop_another_section(self) -> None:
        h3c_bad = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="alarm_fb",
                    command="display alarm current",
                    replaces="logbuffer",
                ),
            ),
        )
        with _extra_series(h3c_bad):
            selected = get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            alarm_names = _planned_alarm_names(selected)
        collected = {c.name: c.command for c in selected}
        self.assertEqual(collected["logbuffer"], "display logbuffer size 50")
        self.assertEqual(collected["alarm"], "display alarm")
        self.assertNotIn("alarm_fb", collected)
        self.assertEqual(alarm_names, H3C_ALARM_CANDIDATES)
        alarms = parse_h3c_standard(
            {"alarm": _REJECT},
            now=_NOW,
            alarm_names=alarm_names,
        )["alarms"]
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertEqual(alarms["inputs"]["logs"], ["logbuffer"])
        for name in alarms["inputs"]["alarms"]:
            self.assertIn(name, collected)
        meta_rows = [
            _cmd(command.name, ok=False, error=_REJECT.strip())
            if command.name in {"alarm", "logbuffer"}
            else _cmd(command.name, ok=True, nonblank=False, nbytes=0)
            for command in selected
        ]
        root = _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=_meta(meta_rows))
        warnings = _warnings(root, "lab-sw")
        logs = [row for row in warnings if row["message"].startswith("近期日志")]
        self.assertEqual(len(logs), 1, warnings)
        self.assertEqual(logs[0]["code"], "command_failed")
        self.assertIn("logbuffer", logs[0]["message"])
        self.assertIn("未评估", logs[0]["message"])
        alarms_warned = [row for row in warnings if row["message"].startswith("活跃告警")]
        self.assertEqual(len(alarms_warned), 1, warnings)
        self.assertIn("未评估", alarms_warned[0]["message"])
        self.assertEqual(_analyze(root)["inspected"][0]["outcome"], "parse_warning")

        verified = "5.160 (USG9560 V500R001C60SPC500)"
        hw_bad = SeriesProfile(
            vendor="Huawei",
            series=("USG9560",),
            section="temperature",
            verified_software="V500R001C60SPC500",
            commands=(
                SeriesCommand(
                    name="temp_log",
                    command="display logbuffer",
                    replaces="logbuffer",
                ),
            ),
        )
        with _extra_series(hw_bad):
            hw_selected = get_standard_commands(
                "Huawei", "firewall", model="USG9560", software=verified
            )
        hw = {c.name: c.command for c in hw_selected}
        self.assertEqual(hw["temperature"], "display temperature")
        self.assertEqual(hw["logbuffer"], "display logbuffer size 50")
        self.assertNotIn("temp_log", hw)
        hw_alarms = parse_huawei_standard({})["alarms"]
        self.assertEqual(hw_alarms["inputs"]["logs"], ["logbuffer"])
        hw_meta = [
            _cmd(command.name, ok=False, error=_REJECT.strip())
            if command.name == "logbuffer"
            else _cmd(command.name, ok=True, nonblank=False, nbytes=0)
            for command in hw_selected
        ]
        hw_root = _root_with(
            "lab-usg",
            vendor="Huawei",
            alarms=hw_alarms,
            meta=_meta(hw_meta),
        )
        hw_warnings = _warnings(hw_root, "lab-usg")
        hw_logs = [row for row in hw_warnings if row["message"].startswith("近期日志")]
        self.assertEqual(len(hw_logs), 1, hw_warnings)
        self.assertIn("logbuffer", hw_logs[0]["message"])
        self.assertIn("未评估", hw_logs[0]["message"])

    def test_replace_does_not_duplicate_an_existing_name(self) -> None:
        bad = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="logbuffer",
                    command="display logbuffer",
                    replaces="alarm",
                ),
            ),
        )
        plain = get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
        with _extra_series(bad):
            edited = get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            names = _planned_alarm_names(edited)
        self.assertEqual(
            [(c.name, c.command, c.section) for c in edited],
            [(c.name, c.command, c.section) for c in plain],
        )
        collected = [c.name for c in edited]
        self.assertEqual(collected.count("logbuffer"), 1)
        self.assertEqual(collected.count("alarm"), 1)
        self.assertEqual(
            {c.name: c.command for c in edited}["logbuffer"],
            "display logbuffer size 50",
        )
        self.assertEqual(names, H3C_ALARM_CANDIDATES)

    def test_other_section_append_blocks_a_later_rename_to_that_name(self) -> None:
        logs_append = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="logs",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="logfile",
                    command="display logfile",
                    replaces=None,
                ),
            ),
        )
        alarm_rename = SeriesProfile(
            vendor="H3C",
            series=(_LAB_MODEL,),
            section="alarms",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="logfile",
                    command="display alarm current",
                    replaces="alarm",
                ),
            ),
        )
        with _extra_series(logs_append, alarm_rename):
            edited = get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
            names = _planned_alarm_names(edited)
        collected = {c.name: c.command for c in edited}
        self.assertEqual(collected["alarm"], "display alarm")
        self.assertEqual(collected["logfile"], "display logfile")
        self.assertEqual([c.name for c in edited].count("logfile"), 1)
        self.assertNotIn("display alarm current", collected.values())
        self.assertEqual(names, H3C_ALARM_CANDIDATES)

    def test_rename_outside_plumbed_alarms_is_rejected(self) -> None:
        verified = "5.160 (USG9560 V500R001C60SPC500)"
        rename_logs = SeriesProfile(
            vendor="Huawei",
            series=("USG9560",),
            section="logs",
            verified_software="V500R001C60SPC500",
            commands=(
                SeriesCommand(
                    name="logbuffer_fast",
                    command="display logbuffer",
                    replaces="logbuffer",
                ),
            ),
        )
        plain = get_standard_commands("Huawei", "firewall", model="USG9560", software=verified)
        with _extra_series(rename_logs):
            edited = get_standard_commands(
                "Huawei", "firewall", model="USG9560", software=verified
            )
        self.assertEqual(
            [(c.name, c.command) for c in edited],
            [(c.name, c.command) for c in plain],
        )
        collected = {c.name: c.command for c in edited}
        self.assertEqual(collected["logbuffer"], "display logbuffer size 50")
        self.assertNotIn("logbuffer_fast", collected)
        self.assertEqual(collected["temperature"], "display temperature")
        alarms = parse_huawei_standard({})["alarms"]
        self.assertEqual(alarms["inputs"]["logs"], ["logbuffer"])
        meta = [
            _cmd(command.name, ok=False, error=_REJECT.strip())
            if command.name == "logbuffer"
            else _cmd(command.name, ok=True, nonblank=False, nbytes=0)
            for command in edited
        ]
        root = _root_with("lab-usg", vendor="Huawei", alarms=alarms, meta=_meta(meta))
        warnings = _warnings(root, "lab-usg")
        logs = [row for row in warnings if row["message"].startswith("近期日志")]
        self.assertEqual(len(logs), 1, warnings)
        self.assertEqual(logs[0]["code"], "command_failed")
        self.assertIn("logbuffer", logs[0]["message"])
        self.assertNotIn("logbuffer_fast", logs[0]["message"])
        self.assertIn("未评估", logs[0]["message"])

        # An unplumbed section may still swap the CLI string under the same name.
        swap = SeriesProfile(
            vendor="Huawei",
            series=("S5720",),
            section="logs",
            verified_software="fixture",
            commands=(
                SeriesCommand(
                    name="logbuffer",
                    command="display logbuffer",
                    replaces="logbuffer",
                ),
            ),
        )
        with _extra_series(swap):
            swapped = get_standard_commands(
                "Huawei", "switch", model="S5720", software="fixture"
            )
        self.assertEqual(
            {c.name: c.command for c in swapped}["logbuffer"],
            "display logbuffer",
        )
        self.assertEqual([c.name for c in swapped].count("logbuffer"), 1)

    def test_rename_allow_list_is_the_parser_map(self) -> None:
        """The parser map is the only rename allow-list.

        Collect asks the H3C plugin, and the plugin forwards
        ``h3c_plumbed_inputs``. A section the parser does not read raises
        before the command table changes. ``capabilities`` does not keep a
        second copy of that set.
        """
        import aion.profiles.capabilities as capabilities

        self.assertFalse(hasattr(capabilities, "RENAME_PLUMBED_SECTIONS"))
        self.assertFalse(hasattr(capabilities, "section_command_names"))
        plugin = H3CPlugin()
        self.assertEqual(plugin.plumbed_sections(), h3c_plumbed_inputs())
        self.assertEqual(set(h3c_plumbed_inputs()), {"alarms"})
        src = _ROOT / "src"
        capabilities_tree = ast.parse(
            (src / "aion" / "profiles" / "capabilities.py").read_text(encoding="utf-8")
        )
        defined = {
            node.name
            for node in capabilities_tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertNotIn("section_command_names", defined)
        self.assertNotIn("_rename_plumbed", defined)
        self.assertNotIn("_vendor_standard_commands", defined)
        owners: list[str] = []
        for path in sorted(src.rglob("*.py")):
            module = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(module):
                if not isinstance(node, ast.FunctionDef):
                    continue
                for child in ast.walk(node):
                    if not isinstance(child, ast.Return) or not isinstance(child.value, ast.Dict):
                        continue
                    for value in child.value.values:
                        if isinstance(value, ast.Name) and value.id == "H3C_ALARM_CANDIDATES":
                            owners.append(f"{path.relative_to(src).as_posix()}:{node.name}")
        self.assertEqual(owners, ["aion/parsers/h3c_standard.py:h3c_plumbed_inputs"])
        with self.assertRaises(ValueError) as caught:
            h3c_supplied_alarm_names({"logs": ("logbuffer",)})
        self.assertIn("logs", str(caught.exception))
        self.assertIn("does not accept renamed candidates", str(caught.exception))
        with patch(
            "aion.vendors.h3c.h3c_plumbed_inputs",
            return_value={"logs": ("logbuffer",)},
        ):
            with self.assertRaises(ValueError) as blocked:
                get_standard_commands("H3C", model=_LAB_MODEL, software="fixture")
        self.assertIn("logs", str(blocked.exception))
        plain = [
            (c.name, c.command) for c in get_standard_commands("H3C", model=_LAB_MODEL)
        ]
        self.assertIn(("logbuffer", "display logbuffer size 50"), plain)
        self.assertIn(("alarm", "display alarm"), plain)


class TestUsgTemperature(unittest.TestCase):
    def _text(self) -> str:
        return _read("huawei_usg9560_standard", "temperature.txt")

    def _health(self) -> str:
        return _read("huawei_usg9560_standard", "health.txt")

    def test_sensor_rows_keep_slot_status_and_fatal_limit(self) -> None:
        env = parse_huawei_standard(
            {"temperature": self._text(), "health": self._health()}
        )["environment"]
        temp = env["temperature"]
        self.assertEqual(temp["source"], "temperature")
        # Stored 2026-10-22 ``display temperature``: 61 NORMAL rows.
        self.assertEqual(temp["count"], 61)
        self.assertEqual(temp["abnormal"], 0)
        self.assertEqual(temp["max_c"], 61)
        self.assertTrue(all(item["status"] == "NORMAL" for item in temp["items"]))
        fans = [item for item in temp["items"] if item["sensor"] == "FAN:1/0/0"]
        self.assertEqual(sorted(item["slot"] for item in fans), [18, 19])
        self.assertEqual(sorted(item["current_c"] for item in fans), [28, 29])
        board = next(
            item
            for item in temp["items"]
            if item["slot"] == 1 and item["sensor"] == "LPUF240A:0/72/0"
        )
        self.assertEqual(board["status"], "NORMAL")
        self.assertEqual(board["current_c"], 36)
        self.assertEqual(board["upper_c"], 90)
        e3mb = next(
            item
            for item in temp["items"]
            if item["slot"] == 1 and item["sensor"] == "E3MB:3/73/0"
        )
        self.assertEqual(e3mb["current_c"], 36)
        self.assertNotIn(16, {item["slot"] for item in temp["items"]})
        self.assertNotIn(17, {item["slot"] for item in temp["items"]})
        self.assertIn("temperature", env["inputs"]["temperature"])

    def test_temperature_fixture_is_the_verified_capture(self) -> None:
        """The fixture is the full 2026-10-22 probe, not a rebuilt excerpt.

        Compared offline with the saved ``display temperature`` text from
        2026-10-22 14:11:27.630 +08:00. The git blob stores 120 LF lines.
        Checkout may rewrite those endings, so this check compares
        newline-normalized text, not raw CRLF bytes. Same headers,
        separators, column spacing, and sensor rows. Nothing was omitted.
        Slot 1/4/5/9/10/11 use the wide header and a 63-dash rule. Slot 18/19
        use the narrow header and a 65-dash rule. SlotID16 and SlotID17 are
        bare headers. Those differences are in the capture.
        """
        path = _FIXTURES / "huawei_usg9560_standard" / "temperature.txt"
        raw = path.read_bytes()
        # The git blob is LF. Checkout may rewrite it as CRLF. Compare
        # normalized text, not raw line-ending bytes.
        text = raw.decode("utf-8").replace("\r\n", "\n")
        self.assertTrue(text.startswith("2026-10-22 14:11:27.630 +08:00\n"))
        self.assertEqual(text.count("\n"), 120)
        lines = text.splitlines()
        self.assertEqual(len(lines), 120)
        wide = "PCB       I2C Addr Chl  Status  Minor Major Fatal Adj_speed Temp"
        narrow = "PCB   I2C Addr Chl  Status  Minor Major Fatal Adj_speed Temp "
        self.assertEqual(lines[3], wide)
        self.assertEqual(lines[5], "-" * 63)
        self.assertEqual(lines[2], " Base-Board, Unit:C, Slot1")
        self.assertEqual(lines[107], " Base-Board, Unit:C, SlotID18")
        self.assertEqual(lines[108], narrow)
        self.assertEqual(lines[110], "-" * 65)
        self.assertEqual(lines[115], " Base-Board, Unit:C, SlotID19")
        self.assertEqual(lines[102], "SlotID16 :")
        self.assertEqual(lines[103], "")
        self.assertEqual(lines[104], "SlotID17 :")
        self.assertEqual(lines[105], "")
        self.assertEqual(sum(1 for line in lines if "NORMAL" in line), 61)
        self.assertTrue(lines[-1].startswith("FAN   1   0    0    NORMAL"))

    def test_major_row_uses_existing_temperature_deduction(self) -> None:
        text = (
            "SlotID2 :\n"
            "PCB       I2C Addr Chl  Status  Minor Major Fatal Adj_speed Temp\n"
            "LPUF240A  0   72   0    MAJOR   82    85    90    70   80   96\n"
        )
        env = parse_huawei_standard({"temperature": text})["environment"]
        temp = env["temperature"]
        self.assertEqual(temp["count"], 1)
        self.assertEqual(temp["abnormal"], 1)
        self.assertEqual(temp["items"][0]["status"], "MAJOR")
        self.assertEqual(temp["items"][0]["current_c"], 96)
        self.assertEqual(temp["items"][0]["upper_c"], 90)
        root = _root_with("lab-usg", vendor="Huawei", environment=env)
        analysis = _analyze(root)
        risks = [row for row in analysis["risks"] if row["device_id"] == "lab-usg"]
        self.assertEqual([row["code"] for row in risks], ["temperature_abnormal"])
        self.assertEqual(risks[0]["severity"], "P2")
        self.assertEqual(risks[0]["deduction"], DEDUCTION_TEMP)
        self.assertEqual(DEDUCTION_TEMP, 5)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 5)

    def test_cpu_memory_health_stays_unevaluated(self) -> None:
        env = parse_huawei_standard({"health": self._health()})["environment"]
        self.assertIsNone(env["temperature"]["source"])
        self.assertEqual(env["temperature"]["count"], 0)
        self.assertEqual(env["inputs"]["temperature"], ["temperature"])
        meta = _meta(
            [
                _cmd("temperature", ok=False, error="Error:Too many parameters found at '^' position."),
                _cmd("health", ok=True),
            ]
        )
        warnings = _warnings(
            _root_with("lab-usg", vendor="Huawei", environment=env, meta=meta),
            "lab-usg",
        )
        temp = [row for row in warnings if row["message"].startswith("温度")]
        self.assertEqual(len(temp), 1, warnings)
        self.assertEqual(temp[0]["code"], "command_failed")
        self.assertIn("temperature", temp[0]["message"])
        self.assertNotIn("health", temp[0]["message"])
        self.assertIn("未评估", temp[0]["message"])

    def test_nonempty_unparseable_temperature_is_not_normal(self) -> None:
        env = parse_huawei_standard(
            {"temperature": "not a sensor table\n", "health": self._health()}
        )["environment"]
        self.assertEqual(env["temperature"]["source"], "temperature")
        self.assertEqual(env["temperature"]["count"], 0)
        self.assertEqual(env["temperature"]["items"], [])
        analysis = _analyze(_root_with("lab-usg", vendor="Huawei", environment=env))
        warnings = [
            row
            for row in analysis["parse_warnings"]
            if row.get("device_id") == "lab-usg" and row["message"].startswith("温度")
        ]
        self.assertEqual(len(warnings), 1, analysis["parse_warnings"])
        self.assertEqual(warnings[0]["code"], "environment_unparsed")
        self.assertNotIn(
            "temperature_abnormal",
            [row["code"] for row in analysis["risks"] if row["device_id"] == "lab-usg"],
        )
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_health_text_in_temperature_slot_is_not_a_sensor_table(self) -> None:
        env = parse_huawei_standard({"temperature": self._health()})["environment"]
        self.assertEqual(env["temperature"]["count"], 0)
        self.assertEqual(env["temperature"]["source"], "temperature")

    def test_collect_sends_bare_display_temperature(self) -> None:
        root = _temp_root()
        inv = root / "inventory.json"
        _write_json(
            inv,
            [
                {
                    "id": "fw-1",
                    "hostname": "HOST-fw-1",
                    "management_ip": "10.0.0.8",
                    "vendor": "Huawei",
                    "device_type": "firewall",
                    "model": "USG9560",
                    "role": "access",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
        )
        key = root / "dummy_key"
        key.write_text("x", encoding="utf-8")
        _write_json(
            root / "data" / _DAY.isoformat() / "fw-1" / "identity.json",
            {"software_version": "5.160 (USG9560 V500R001C60SPC500)"},
        )
        seen: list[str] = []
        temp_text = self._text()
        health = self._health()

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                _ = timeout
                seen.append(command)
                if command == "display temperature":
                    return temp_text
                if command == "display health":
                    return health
                return ""

        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            result = collect_one(
                "fw-1",
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=_DAY,
                project_root=root,
            )
        self.assertTrue(result.success, result.message)
        self.assertIn("display temperature", seen)
        self.assertNotIn("display temperature all", seen)
        raw_dir = root / "raw" / _DAY.isoformat() / "fw-1"
        self.assertTrue((raw_dir / "display_temperature.txt").is_file())
        self.assertFalse((raw_dir / "display_temperature_all.txt").exists())
        environment = json.loads(
            (root / "data" / _DAY.isoformat() / "fw-1" / "environment.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(environment["temperature"]["source"], "temperature")
        self.assertEqual(environment["temperature"]["count"], 61)
        self.assertEqual(environment["temperature"]["abnormal"], 0)
        meta = json.loads(
            (root / "data" / _DAY.isoformat() / "fw-1" / "meta_standard.json").read_text(
                encoding="utf-8"
            )
        )
        temperature = next(row for row in meta["commands"] if row["name"] == "temperature")
        self.assertEqual(temperature["command"], "display temperature")
        self.assertTrue(temperature["ok"])
        _write_json(
            root / "docs" / "device-inventory.json",
            [
                {
                    "id": "fw-1",
                    "hostname": "HOST-fw-1",
                    "management_ip": "10.0.0.8",
                    "vendor": "Huawei",
                    "device_type": "firewall",
                    "role": "access",
                    "enabled": True,
                }
            ],
        )
        warnings = _warnings(root, "fw-1")
        self.assertFalse(any(row["message"].startswith("温度") for row in warnings), warnings)

    def test_collect_without_verified_software_keeps_temperature_all(self) -> None:
        root = _temp_root()
        inv = root / "inventory.json"
        _write_json(
            inv,
            [
                {
                    "id": "fw-1",
                    "hostname": "HOST-fw-1",
                    "management_ip": "10.0.0.8",
                    "vendor": "Huawei",
                    "device_type": "firewall",
                    "model": "USG9560",
                    "role": "access",
                    "enabled": True,
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
        )
        key = root / "dummy_key"
        key.write_text("x", encoding="utf-8")
        seen: list[str] = []

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                _ = timeout
                seen.append(command)
                return ""

        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            result = collect_one(
                "fw-1",
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=_DAY,
                project_root=root,
            )
        self.assertTrue(result.success, result.message)
        self.assertIn("display temperature all", seen)
        self.assertNotIn("display temperature", seen)

    def test_unreadable_identity_keeps_display_temperature_all(self) -> None:
        """A model match does not select the series command without software."""
        payloads = {
            "bad-utf8": b"\xff\xfe not utf-8",
            "bad-json": b"{",
            "not-object": b"[]\n",
            "blank-version": b'{"software_version": "  "}\n',
            "non-string": b'{"software_version": 500}\n',
        }
        for label, payload in payloads.items():
            root = _temp_root()
            inv = root / "inventory.json"
            _write_json(
                inv,
                [
                    {
                        "id": "fw-1",
                        "hostname": "HOST-fw-1",
                        "management_ip": "10.0.0.8",
                        "vendor": "Huawei",
                        "device_type": "firewall",
                        "model": "USG9560",
                        "role": "access",
                        "enabled": True,
                        "username": "nmclaw",
                        "ssh_port": 22,
                        "ssh_key": "nmclaw_rsa",
                    }
                ],
            )
            key = root / "dummy_key"
            key.write_text("x", encoding="utf-8")
            identity = root / "data" / _DAY.isoformat() / "fw-1" / "identity.json"
            identity.parent.mkdir(parents=True, exist_ok=True)
            identity.write_bytes(payload)
            seen: list[str] = []

            class _FakeClient:
                def __init__(self, **_kwargs: object) -> None:
                    pass

                def __enter__(self) -> "_FakeClient":
                    return self

                def __exit__(self, *_exc: object) -> None:
                    return None

                def run(self, command: str, timeout: float | None = None) -> str:
                    _ = timeout
                    seen.append(command)
                    return ""

            with (
                patch("aion.collect.SSHClient", _FakeClient),
                patch("aion.collect.resolve_device_ssh_key", return_value=key),
            ):
                result = collect_one(
                    "fw-1",
                    profile="standard",
                    inventory_path=inv,
                    settings={"ssh": {}},
                    day=_DAY,
                    project_root=root,
                )
            self.assertTrue(result.success, result.message)
            self.assertIn("display temperature all", seen, label)
            self.assertNotIn("display temperature", seen, label)

    def test_other_vendors_ignore_usg_software(self) -> None:
        verified = "5.160 (USG9560 V500R001C60SPC500)"
        for vendor, device_type in (
            ("H3C", None),
            ("DPtech", "switch"),
            ("DPtech", "loadbalancer"),
        ):
            plain = [
                (c.name, c.command) for c in get_standard_commands(vendor, device_type)
            ]
            marked = [
                (c.name, c.command)
                for c in get_standard_commands(
                    vendor, device_type, model="USG9560", software=verified
                )
            ]
            self.assertEqual(plain, marked, (vendor, device_type))
            self.assertNotIn("display temperature", [command for _name, command in marked])

    def test_unknown_software_keeps_generic_temperature_unevaluated(self) -> None:
        for software in (None, "", "V500R001C60", "V500R001C60SPC500EXTRA"):
            cmds = get_standard_commands(
                "Huawei", "firewall", model="USG9560", software=software
            )
            self.assertEqual(
                {c.name: c.command for c in cmds}["temperature"],
                "display temperature all",
                software,
            )
        env = parse_huawei_standard({"health": self._health()})["environment"]
        self.assertIsNone(env["temperature"]["source"])
        meta = _meta(
            [
                _cmd(
                    "temperature",
                    ok=False,
                    error="Error:Too many parameters found at '^' position.",
                ),
                _cmd("health", ok=True),
            ]
        )
        root = _root_with("lab-usg", vendor="Huawei", environment=env, meta=meta)
        warnings = _warnings(root, "lab-usg")
        temp = [row for row in warnings if row["message"].startswith("温度")]
        self.assertEqual(len(temp), 1, warnings)
        self.assertEqual(temp[0]["code"], "command_failed")
        self.assertIn("未评估", temp[0]["message"])
        analysis = _analyze(root)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertNotIn(
            "temperature_abnormal",
            [row["code"] for row in analysis["risks"] if row["device_id"] == "lab-usg"],
        )


class TestH3cAlarmChain(unittest.TestCase):
    def test_parser_ignores_series_registry_until_vendor_passes_names(self) -> None:
        outputs = {"alarm": _REJECT, _FALLBACK: _ALARM_TABLE}
        with _lab_alarm_series():
            direct = parse_h3c_standard(outputs, now=_NOW)["alarms"]
            table = get_standard_commands(
                "H3C", model=_LAB_MODEL, software="fixture"
            )
            via_vendor = H3CPlugin().parse(
                "standard",
                outputs,
                model=_LAB_MODEL,
                software="fixture",
                commands=table,
            )["alarms"]
        self.assertEqual(direct["inputs"]["alarms"], ["alarm"])
        self.assertEqual(direct["active_count"], 0)
        self.assertNotIn("foreign_commands", direct)
        self.assertEqual(via_vendor["active_count"], 2)
        self.assertEqual(via_vendor["inputs"]["alarms"], ["alarm", _FALLBACK])

    def test_primary_rows_stop_and_do_not_merge_fallback(self) -> None:
        alarms = _alarms({"alarm": _ALARM_ONE, _FALLBACK: _ALARM_TABLE, "logbuffer": _LOG_RECENT})
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(alarms["active_sample"], [_ALARM_ROW])
        self.assertEqual(alarms["max_severity"], "WARNING")
        self.assertNotIn(_ALARM_EXTRA, alarms["active_sample"])
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertEqual(alarms["inputs"]["logs"], ["logbuffer"])

    def test_primary_empty_stops_before_fallback_rows(self) -> None:
        for text in (_NO_ALARM, _ALARM_HEADER):
            alarms = _alarms({"alarm": text, _FALLBACK: _ALARM_TABLE})
            self.assertEqual(alarms["active_count"], 0, text)
            self.assertEqual(alarms["inputs"]["alarms"], ["alarm"], text)

    def test_rejected_primary_uses_fallback_rows_once(self) -> None:
        alarms = _alarms(
            {
                "alarm": _REJECT,
                _FALLBACK: _ALARM_TABLE,
                "logbuffer": _LOG_RECENT + _LOG_OLD,
            }
        )
        self.assertEqual(alarms["active_count"], 2)
        self.assertEqual(alarms["active_sample"], [_ALARM_ROW, _ALARM_EXTRA])
        self.assertEqual(alarms["max_severity"], "WARNING")
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm", _FALLBACK])
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertEqual(alarms["recent_log_last_24h_count"], 1)
        self.assertEqual(alarms["log_count"], 2)
        self.assertNotIn(_LOG_RECENT.strip(), alarms["active_sample"])

    def test_fallback_empty_is_zero_not_a_failure(self) -> None:
        alarms = _alarms({"alarm": "", _FALLBACK: _NO_ALARM, "logbuffer": _LOG_RECENT})
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm", _FALLBACK])
        self.assertEqual(alarms["recent_log_last_24h_count"], 1)
        meta = _meta(
            [
                _cmd("alarm", ok=False, error=_REJECT.strip()),
                _cmd(_FALLBACK, ok=True),
                _cmd("logbuffer", ok=True),
            ]
        )
        warnings = _warnings(
            _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta),
            "lab-sw",
        )
        self.assertFalse(any(row["code"] == "command_failed" and "告警" in row["message"] for row in warnings))

    def test_all_candidates_fail_keeps_unevaluated_warning(self) -> None:
        alarms = _alarms({"alarm": _REJECT, _FALLBACK: _REJECT})
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm", _FALLBACK])
        meta = _meta(
            [
                _cmd("alarm", ok=False, error=_REJECT.strip()),
                _cmd(_FALLBACK, ok=False, error=_REJECT.strip()),
            ]
        )
        warnings = _warnings(
            _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta),
            "lab-sw",
        )
        failed = [row for row in warnings if row["code"] == "command_failed"]
        self.assertEqual(len(failed), 1, warnings)
        self.assertIn("alarm", failed[0]["message"])
        self.assertIn(_FALLBACK, failed[0]["message"])
        self.assertIn("未评估", failed[0]["message"])
        analysis = _analyze(_root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta))
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")

    def test_ordinary_log_is_not_an_active_alarm(self) -> None:
        alarms = _alarms({"alarm": "", _FALLBACK: _LOG_RECENT + _LOG_OLD})
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])
        self.assertNotIn(_FALLBACK, alarms["inputs"]["alarms"])
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertEqual(alarms["foreign_commands"], [_FALLBACK])
        meta = _meta(
            [
                _cmd("alarm", ok=False, error=_REJECT.strip()),
                _cmd(_FALLBACK, ok=True),
            ]
        )
        warnings = _warnings(
            _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta),
            "lab-sw",
        )
        failed = [row for row in warnings if row["code"] == "command_failed"]
        self.assertEqual(len(failed), 1, warnings)
        message = failed[0]["message"]
        self.assertIn("alarm", message)
        self.assertIn("失败", message)
        self.assertIn(_REJECT.strip(), message)
        self.assertIn(_FALLBACK, message)
        self.assertIn("成功但不是告警表", message)
        self.assertIn("未评估", message)
        self.assertNotIn("全部失败", message)

    def test_unknown_model_ignores_unregistered_fallback(self) -> None:
        alarms = _alarms(
            {"alarm": "", _FALLBACK: _ALARM_TABLE},
            model="S9999-NEW",
        )
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertNotIn(_FALLBACK, alarms["inputs"]["alarms"])

    def test_existing_s10506_table_is_unchanged(self) -> None:
        raw = {
            "alarm": _read("h3c_s10506_standard", "alarm.txt"),
            "logbuffer": _read("h3c_s10506_standard", "logbuffer.txt"),
        }
        current = parse_h3c_standard(raw, now=_NOW)
        named = H3CPlugin().parse("standard", raw, model="S10506", software=None)
        self.assertEqual(current["alarms"]["active_count"], 2)
        self.assertEqual(named["alarms"]["active_count"], 2)
        self.assertEqual(current["alarms"]["inputs"]["alarms"], ["alarm"])
        self.assertEqual(named["alarms"]["max_severity"], "INFO")

    def test_cli_accepted_empty_alarm_is_not_a_failure(self) -> None:
        alarms = parse_h3c_standard({"alarm": _NO_ALARM}, now=_NOW)["alarms"]
        self.assertEqual(alarms["active_count"], 0)
        meta = _meta([_cmd("alarm", ok=True)])
        warnings = _warnings(
            _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta),
            "lab-sw",
        )
        self.assertFalse(any(row["code"] == "command_failed" for row in warnings))
        self.assertEqual(alarms["alarm_outcome"], "empty")

    def test_blank_alarm_chain_stays_unevaluated(self) -> None:
        """Blank output is not a valid zero. Explicit empty and a real table are.

        A blank primary, and a rejected primary followed by a blank fallback,
        keep one ``command_failed`` hint. ``NO alarm`` and a header with no
        data rows stay silent. A later alarm table clears the hint. Huawei
        blank ``alarm_active`` has no chain outcome and stays silent.
        """
        blank = parse_h3c_standard({"alarm": " \r\n"}, now=_NOW)["alarms"]
        self.assertEqual(blank["alarm_outcome"], "unevaluated")
        self.assertEqual(blank["active_count"], 0)
        self.assertEqual(blank["inputs"]["alarms"], ["alarm"])
        self.assertNotIn("foreign_commands", blank)
        blank_root = _root_with(
            "lab-blank",
            vendor="H3C",
            alarms=blank,
            meta=_meta([_cmd("alarm", ok=True, nonblank=False, nbytes=3)]),
        )
        blank_warnings = [
            row
            for row in _warnings(blank_root, "lab-blank")
            if row["code"] == "command_failed" and row["message"].startswith("活跃告警")
        ]
        self.assertEqual(len(blank_warnings), 1, _warnings(blank_root, "lab-blank"))
        self.assertIn("alarm", blank_warnings[0]["message"])
        self.assertIn("成功但为空", blank_warnings[0]["message"])
        self.assertIn("未评估", blank_warnings[0]["message"])
        self.assertNotIn("全部失败", blank_warnings[0]["message"])
        self.assertEqual(_analyze(blank_root)["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in _analyze(blank_root)["risks"]), 0)

        chained = _alarms({"alarm": _REJECT, _FALLBACK: " \t\r\n"})
        self.assertEqual(chained["alarm_outcome"], "unevaluated")
        self.assertEqual(chained["active_count"], 0)
        self.assertEqual(chained["inputs"]["alarms"], ["alarm", _FALLBACK])
        chained_meta = _meta(
            [
                _cmd("alarm", ok=False, error=_REJECT.strip()),
                _cmd(_FALLBACK, ok=True, nonblank=False, nbytes=4),
            ]
        )
        chained_root = _root_with(
            "lab-chain", vendor="H3C", alarms=chained, meta=chained_meta
        )
        chained_warnings = [
            row
            for row in _warnings(chained_root, "lab-chain")
            if row["code"] == "command_failed" and row["message"].startswith("活跃告警")
        ]
        self.assertEqual(len(chained_warnings), 1, _warnings(chained_root, "lab-chain"))
        chained_message = chained_warnings[0]["message"]
        self.assertIn("alarm", chained_message)
        self.assertIn("失败", chained_message)
        self.assertIn(_REJECT.strip(), chained_message)
        self.assertIn(_FALLBACK, chained_message)
        self.assertIn("成功但为空", chained_message)
        self.assertIn("未评估", chained_message)
        self.assertNotIn("全部失败", chained_message)
        self.assertEqual(chained_warnings[0]["file"], "meta_standard.json")

        for text in (_NO_ALARM, "No alarm information.\n", _ALARM_HEADER):
            accepted = parse_h3c_standard({"alarm": text}, now=_NOW)["alarms"]
            self.assertEqual(accepted["alarm_outcome"], "empty", text)
            self.assertEqual(accepted["active_count"], 0, text)
            self.assertEqual(accepted["inputs"]["alarms"], ["alarm"], text)
            accepted_root = _root_with(
                "lab-zero",
                vendor="H3C",
                alarms=accepted,
                meta=_meta([_cmd("alarm", ok=True)]),
            )
            self.assertFalse(
                any(
                    row["code"] == "command_failed" and row["message"].startswith("活跃告警")
                    for row in _warnings(accepted_root, "lab-zero")
                ),
                text,
            )

        table = _alarms({"alarm": _REJECT, _FALLBACK: _ALARM_TABLE})
        self.assertEqual(table["alarm_outcome"], "rows")
        self.assertEqual(table["active_count"], 2)
        self.assertEqual(table["inputs"]["alarms"], ["alarm", _FALLBACK])
        self.assertNotIn("foreign_commands", table)
        table_root = _root_with(
            "lab-table",
            vendor="H3C",
            alarms=table,
            meta=_meta(
                [
                    _cmd("alarm", ok=False, error=_REJECT.strip()),
                    _cmd(_FALLBACK, ok=True),
                ]
            ),
        )
        self.assertFalse(
            any(
                row["code"] == "command_failed" and row["message"].startswith("活跃告警")
                for row in _warnings(table_root, "lab-table")
            ),
            _warnings(table_root, "lab-table"),
        )

        huawei = parse_huawei_standard({"alarm_active": " \r\n"})["alarms"]
        self.assertNotIn("alarm_outcome", huawei)
        self.assertEqual(huawei["active_count"], 0)
        huawei_root = _root_with(
            "lab-hw",
            vendor="Huawei",
            alarms=huawei,
            meta=_meta([_cmd("alarm_active", ok=True, nonblank=False, nbytes=3)]),
        )
        self.assertFalse(
            any(row["message"].startswith("活跃告警") for row in _warnings(huawei_root, "lab-hw")),
            _warnings(huawei_root, "lab-hw"),
        )

    def test_collect_fallback_success_clears_the_warning(self) -> None:
        root = _temp_root()
        inv = root / "inventory.json"
        device = {
            "id": "sw-1",
            "hostname": "HOST-sw-1",
            "management_ip": "10.0.0.14",
            "vendor": "H3C",
            "device_type": "switch",
            "model": _LAB_MODEL,
            "role": "access",
            "enabled": True,
            "username": "nmclaw",
            "ssh_port": 22,
            "ssh_key": "nmclaw_rsa",
        }
        _write_json(inv, [device])
        key = root / "dummy_key"
        key.write_text("x", encoding="utf-8")
        _write_json(
            root / "data" / _DAY.isoformat() / "sw-1" / "identity.json",
            {"software_version": "fixture"},
        )
        seen: list[str] = []

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                _ = timeout
                seen.append(command)
                if command == "display alarm":
                    return _REJECT
                if command == "display alarm current":
                    return _ALARM_TABLE
                if command == "display logbuffer size 50":
                    return _LOG_RECENT + _LOG_OLD
                if command == "display clock":
                    return "16:38:34 bj Fri 10/21/2026\n"
                return ""

        with (
            _lab_alarm_series(),
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=key),
        ):
            result = collect_one(
                "sw-1",
                profile="standard",
                inventory_path=inv,
                settings={"ssh": {}},
                day=_DAY,
                project_root=root,
            )
        self.assertTrue(result.success, result.message)
        self.assertIn("display alarm", seen)
        self.assertIn("display alarm current", seen)
        alarms = json.loads(
            (root / "data" / _DAY.isoformat() / "sw-1" / "alarms.json").read_text(encoding="utf-8")
        )
        self.assertEqual(alarms["active_count"], 2)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm", _FALLBACK])
        self.assertEqual(alarms["time_filter"], "parsed")
        self.assertEqual(alarms["recent_log_last_24h_count"], 1)
        _write_json(root / "docs" / "device-inventory.json", [device])
        warnings = _warnings(root, "sw-1")
        self.assertFalse(
            any(row["code"] == "command_failed" and row["message"].startswith("活跃告警") for row in warnings),
            warnings,
        )

    def test_foreign_success_is_not_a_valid_alarm_source(self) -> None:
        alarms = _alarms({"alarm": "not an alarm table\n", _FALLBACK: "ordinary log text\n"})
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])
        self.assertEqual(alarms["inputs"]["alarms"], [])
        self.assertEqual(alarms["foreign_commands"], ["alarm", _FALLBACK])
        meta = _meta(
            [
                _cmd("alarm", ok=True),
                _cmd(_FALLBACK, ok=True),
            ]
        )
        root = _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta)
        warnings = _warnings(root, "lab-sw")
        failed = [row for row in warnings if row["code"] == "command_failed"]
        self.assertEqual(len(failed), 1, warnings)
        self.assertIn("alarm", failed[0]["message"])
        self.assertIn(_FALLBACK, failed[0]["message"])
        self.assertIn("不是告警表", failed[0]["message"])
        self.assertIn("未评估", failed[0]["message"])
        self.assertNotIn("全部失败", failed[0]["message"])
        analysis = _analyze(root)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")

    def test_foreign_primary_does_not_hide_a_later_alarm_table(self) -> None:
        alarms = _alarms({"alarm": "not an alarm table\n", _FALLBACK: _ALARM_TABLE})
        self.assertEqual(alarms["active_count"], 2)
        self.assertEqual(alarms["inputs"]["alarms"], [_FALLBACK])
        self.assertNotIn("foreign_commands", alarms)
        self.assertNotIn("Chassis", " ".join(alarms["active_sample"]))
        meta = _meta(
            [
                _cmd("alarm", ok=True),
                _cmd(_FALLBACK, ok=True),
            ]
        )
        warnings = _warnings(
            _root_with("lab-sw", vendor="H3C", alarms=alarms, meta=meta),
            "lab-sw",
        )
        self.assertFalse(any(row["code"] == "command_failed" for row in warnings), warnings)

    def test_multichassis_header_is_not_an_alarm_row(self) -> None:
        text = _read(_S9810_ALARM, "alarm.txt")
        # Checkout may rewrite LF as CRLF. The capture itself is LF.
        self.assertEqual(text.replace("\r\n", "\n"), _S9810_ALARM_TEXT)
        self.assertNotIn("Power supply failed", text)
        self.assertNotIn("Fan absent", text)
        direct = parse_h3c_standard({"alarm": text}, now=_NOW)["alarms"]
        self.assertEqual(direct["active_count"], 1)
        self.assertEqual(direct["active_sample"], [_S9810_ALARM_ROW])
        self.assertFalse(any(line.startswith("Chassis") for line in direct["active_sample"]))
        self.assertEqual(direct["max_severity"], "ERROR")
        chained = _alarms({"alarm": _REJECT, _FALLBACK: text})
        self.assertEqual(chained["active_count"], 1)
        self.assertEqual(chained["active_sample"], [_S9810_ALARM_ROW])
        self.assertEqual(chained["max_severity"], "ERROR")
        self.assertEqual(chained["inputs"]["alarms"], ["alarm", _FALLBACK])
        self.assertFalse(any(line.startswith("Chassis") for line in chained["active_sample"]))
        self.assertNotIn("foreign_commands", chained)
        header_only = _alarms({"alarm": "Chassis Slot CPU Level Info\n"})
        self.assertEqual(header_only["active_count"], 0)
        self.assertEqual(header_only["inputs"]["alarms"], ["alarm"])
        self.assertNotIn("foreign_commands", header_only)

    def test_multichassis_rows_keep_their_level(self) -> None:
        text = _read(_S9810_ALARM, "alarm.txt")
        alarms = parse_h3c_standard({"alarm": text}, now=_NOW)["alarms"]
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(alarms["active_sample"], [_S9810_ALARM_ROW])
        self.assertEqual(alarms["max_severity"], "ERROR")


class TestH3cSingleAlarmCommand(unittest.TestCase):
    """Production H3C models have one ``alarm`` candidate and no fallback."""

    def _single(self, text: str) -> dict[str, Any]:
        return parse_h3c_standard({"alarm": text}, now=_NOW)["alarms"]

    def _alarm_warnings(self, alarms: dict[str, Any]) -> list[dict[str, Any]]:
        meta = _meta([_cmd("alarm", ok=True)])
        rows = _warnings(_root_with("sw-1", vendor="H3C", alarms=alarms, meta=meta), "sw-1")
        return [row for row in rows if row["code"] == "command_failed"]

    def test_foreign_alarm_text_emits_one_command_failed_warning(self) -> None:
        alarms = self._single("not an alarm table\n")
        self.assertEqual(alarms["foreign_commands"], ["alarm"])
        self.assertEqual(alarms["inputs"]["alarms"], [])
        failed = self._alarm_warnings(alarms)
        self.assertEqual(len(failed), 1, failed)
        self.assertEqual(failed[0]["file"], "alarms.json")
        self.assertIn("不是告警表", failed[0]["message"])
        self.assertIn("未评估", failed[0]["message"])
        self.assertNotIn("全部失败", failed[0]["message"])

    def test_nonempty_foreign_text_is_unevaluated(self) -> None:
        # Four fields like a data row, but no alarm-table header.
        alarms = self._single("1 0 WARNING ordinary text that is not a table\n")
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["active_sample"], [])
        self.assertEqual(alarms["inputs"]["alarms"], [])
        self.assertEqual(alarms["foreign_commands"], ["alarm"])
        failed = self._alarm_warnings(alarms)
        self.assertEqual(len(failed), 1, failed)
        self.assertIn("不是告警表", failed[0]["message"])
        self.assertIn("未评估", failed[0]["message"])

    def test_short_unparseable_text_is_unevaluated(self) -> None:
        alarms = self._single("???\n")
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["foreign_commands"], ["alarm"])
        self.assertEqual(len(self._alarm_warnings(alarms)), 1)

    def test_no_alarm_information_is_a_valid_zero(self) -> None:
        alarms = self._single("No alarm information.\n")
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertNotIn("foreign_commands", alarms)
        self.assertEqual(self._alarm_warnings(alarms), [])

    def test_rejected_command_stays_declared(self) -> None:
        alarms = self._single(_REJECT)
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertNotIn("foreign_commands", alarms)

    def test_three_column_table_rows_are_parsed(self) -> None:
        alarms = self._single("Slot Level Info\n1 CRITICAL Overheat\n")
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(alarms["active_sample"], ["1 CRITICAL Overheat"])
        self.assertEqual(alarms["max_severity"], "CRITICAL")
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])
        self.assertEqual(self._alarm_warnings(alarms), [])

    def test_header_with_rows_that_do_not_fit_is_not_zero(self) -> None:
        alarms = self._single("Slot   CPU   Level   Info\nOverheat\n")
        self.assertEqual(alarms["active_count"], 0)
        self.assertEqual(alarms["inputs"]["alarms"], [])
        self.assertEqual(alarms["foreign_commands"], ["alarm"])
        self.assertEqual(len(self._alarm_warnings(alarms)), 1)

    def test_wrapped_info_line_is_not_an_extra_alarm(self) -> None:
        text = f"Slot   CPU   Level   Info\n{_ALARM_ROW}\n       and recovered later today.\n"
        alarms = self._single(text)
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(alarms["active_sample"], [_ALARM_ROW])
        self.assertEqual(alarms["max_severity"], "WARNING")

    def test_punctuated_header_stays_unevaluated_and_other_sections_parse(self) -> None:
        """``Info:`` / ``Info.`` must not raise or become a valid zero-alarm table."""
        common = {
            "irf_configuration": "1 32 disable disable\n",
            "power": "Power 1 State: Normal\n",
            "fan": "Fan 1 State: Normal\n",
            "clock": "16:38:34 bj Fri 08/14/2026\nTime Zone : bj add 08:00:00\n",
        }
        cases = (
            ("Slot Level Info:", "1 CRITICAL Overheat"),
            ("Slot   CPU   Level   Info:", "1  0  WARNING  Overheat"),
            ("Slot   CPU   Level   Info.", "1 0 ERROR Power failed"),
            ("Slot CPU Level Info,", "- - INFO Power 2 is absent."),
            ("Slot CPU Level Info;", "1 0 CRITICAL Board hot"),
            ("Chassis Slot CPU Level Info:", _S9810_ALARM_ROW),
            ("Chassis Slot CPU Level Info-----", _S9810_ALARM_ROW),
        )
        for header, row in cases:
            parsed = parse_h3c_standard(
                {**common, "alarm": f"{header}\n{row}\n"},
                now=_NOW,
            )
            alarms = parsed["alarms"]
            with self.subTest(header=header):
                self.assertEqual(alarms["active_count"], 0)
                self.assertIsNone(alarms["max_severity"])
                self.assertEqual(alarms["active_sample"], [])
                self.assertEqual(alarms["inputs"]["alarms"], [])
                self.assertEqual(alarms["foreign_commands"], ["alarm"])
                self.assertEqual(len(self._alarm_warnings(alarms)), 1)
                self.assertEqual(parsed["stack"]["stack_type"], "irf")
                self.assertEqual(parsed["stack"]["members"][0]["chassis_id"], 1)
                self.assertEqual(parsed["stack"]["members"][0]["priority"], 32)
                power = parsed["environment"]["power"]
                self.assertEqual(power["count"], 1)
                self.assertEqual(power["items"][0]["id"], "PWR1")
                self.assertEqual(power["items"][0]["state"], "Normal")
                fans = parsed["environment"]["fans"]
                self.assertEqual(fans["count"], 1)
                self.assertEqual(fans["items"][0]["id"], "FAN1")
                self.assertEqual(parsed["clock"]["device_time"], "2026-08-14 16:38:34+08:00")
                self.assertEqual(parsed["clock"]["timezone"], "bj+08:00")

    def test_info_continuation_severity_words_are_not_alarms(self) -> None:
        four = self._single(
            "Slot   CPU   Level   Info\n"
            "-      -     INFO    Power 2 is absent.\n"
            "port link error on board 3\n"
            "port link warning on board 3\n"
            "port link critical on board 3\n"
        )
        self.assertEqual(four["active_count"], 1)
        self.assertEqual(four["max_severity"], "INFO")
        self.assertTrue(any("Power 2 is absent" in line for line in four["active_sample"]))
        self.assertFalse(any("port link" in line for line in four["active_sample"]))
        self.assertEqual(four["inputs"]["alarms"], ["alarm"])
        self.assertNotIn("foreign_commands", four)

        three = self._single(
            "Slot Level Info\n"
            "1 NOTICE Board warm\n"
            "link error detected at 08:00\n"
            "link warning detected at 08:00\n"
            "link critical detected at 08:00\n"
        )
        self.assertEqual(three["active_count"], 1)
        self.assertEqual(three["max_severity"], "NOTICE")
        self.assertEqual(three["active_sample"], ["1 NOTICE Board warm"])

        real_three = self._single("Slot Level Info\n1 CRITICAL Overheat\n")
        self.assertEqual(real_three["active_count"], 1)
        self.assertEqual(real_three["max_severity"], "CRITICAL")
        real_four = self._single("Slot CPU Level Info\n1 0 ERROR Power failed\n")
        self.assertEqual(real_four["active_count"], 1)
        self.assertEqual(real_four["max_severity"], "ERROR")

        stored = parse_h3c_standard(
            {"alarm": _read("h3c_s10506_standard", "alarm.txt")},
            now=_NOW,
        )["alarms"]
        self.assertEqual(stored["active_count"], 2)
        self.assertEqual(stored["max_severity"], "INFO")
        stored_chassis = _read(_S9810_ALARM, "alarm.txt")
        parsed_chassis = parse_h3c_standard({"alarm": stored_chassis}, now=_NOW)["alarms"]
        self.assertEqual(parsed_chassis["active_count"], 1)
        self.assertEqual(parsed_chassis["active_sample"], [_S9810_ALARM_ROW])
        self.assertEqual(parsed_chassis["max_severity"], "ERROR")
        with_continuation = parse_h3c_standard(
            {"alarm": stored_chassis + "fan tray board emergency now\n"},
            now=_NOW,
        )["alarms"]
        self.assertEqual(with_continuation["active_count"], 1)
        self.assertEqual(with_continuation["active_sample"], [_S9810_ALARM_ROW])
        self.assertEqual(with_continuation["max_severity"], "ERROR")
        self.assertFalse(
            any("emergency" in line.lower() for line in with_continuation["active_sample"])
        )

        only_four = self._single("Slot   CPU   Level   Info\nport link error on board 3\n")
        self.assertEqual(only_four["active_count"], 0)
        self.assertIsNone(only_four["max_severity"])
        self.assertEqual(only_four["foreign_commands"], ["alarm"])
        only_three = self._single("Slot Level Info\nlink error detected at 08:00\n")
        self.assertEqual(only_three["active_count"], 0)
        self.assertIsNone(only_three["max_severity"])
        self.assertEqual(only_three["foreign_commands"], ["alarm"])


class TestThreeColumnChain(unittest.TestCase):
    def test_three_column_rows_stop_the_chain(self) -> None:
        alarms = _alarms({"alarm": "Slot Level Info\n1 CRITICAL Overheat\n", _FALLBACK: _ALARM_TABLE})
        self.assertEqual(alarms["active_count"], 1)
        self.assertEqual(alarms["max_severity"], "CRITICAL")
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])

    def test_unfit_rows_fall_through_to_a_valid_table(self) -> None:
        alarms = _alarms({"alarm": "Slot Level Info\nOverheat\n", _FALLBACK: _ALARM_TABLE})
        self.assertEqual(alarms["active_count"], 2)
        self.assertEqual(alarms["inputs"]["alarms"], [_FALLBACK])
        self.assertNotIn("foreign_commands", alarms)

    def test_punctuated_header_does_not_stop_the_chain(self) -> None:
        alarms = _alarms(
            {
                "alarm": "Slot   CPU   Level   Info:\n1  0  CRITICAL  Overheat\n",
                _FALLBACK: _ALARM_TABLE,
            }
        )
        self.assertEqual(alarms["active_count"], 2)
        self.assertEqual(alarms["max_severity"], "WARNING")
        self.assertEqual(alarms["inputs"]["alarms"], [_FALLBACK])
        self.assertNotIn("foreign_commands", alarms)


class TestWholeTokenMatch(unittest.TestCase):
    def test_model_and_software_share_one_rule(self) -> None:
        from aion.profiles.capabilities import model_has_series, software_has_token

        cases = [
            ("USG9560", "USG9560", True),
            ("Secospace USG9560", "usg9560", True),
            ("USG95600", "USG9560", False),
            ("5.160 (USG9560 V500R001C60SPC500)", "V500R001C60SPC500", True),
            ("5.160 (USG9560 V500R001C60SPC600)", "V500R001C60SPC500", False),
            ("", "USG9560", False),
            (None, "USG9560", False),
            ("USG9560", "  ", False),
        ]
        for text, token, expected in cases:
            with self.subTest(text=text, token=token):
                self.assertIs(model_has_series(text, token), expected)
                self.assertIs(software_has_token(text, token), expected)


if __name__ == "__main__":
    unittest.main()
