"""LAN-125 regression: close the remaining false-healthy / fail-open paths.

- B1: a profile with no summary falls back to ``meta_<profile>.json`` for the
  device row status (success → ok, otherwise fail → existing collect_fail
  rule). ``inspected[].<profile>_status_source`` records ``summary`` / ``meta``.
- B2: standard parsers declare the logical commands each section reads
  (``inputs``). ``command_failed`` fires when the command the parser
  actually reads failed — including an ok command with no payload
  (``bytes == 0``, or ``nonblank`` false) that falls through to a failed
  fallback. Whitespace-only output is not payload even when ``bytes > 0``.
  Old meta without ``nonblank`` keeps the ``bytes`` rule. A successful
  empty command (no logs, a no-info notice, or a blank command the parser
  did read) is not a failure. Huawei ``trapbuffer`` is its own ``traps``
  input, not a ``logbuffer`` fallback. Visibility only, no deduction.
- B3: recent log lines are ordered newest first by parsed time and the full
  recent set (``recent_log_events``) feeds the risk engine; the 8-line
  ``recent_log_sample`` is display only.
- B4: Huawei S5720 ``display fan`` Status column is kept as ``state`` so the
  existing ``env_fan_fault`` rule can fire.
"""

from __future__ import annotations

import inspect
import json
import re
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.load_day import collect_parse_warnings  # noqa: E402
from aion.cockpit.index import rebuild_index  # noqa: E402
from aion.cockpit.read_model import assemble_day  # noqa: E402
from aion.collect import collect_one  # noqa: E402
from aion.parsers._common import DEFAULT_TZ, filter_recent_lines  # noqa: E402
from aion.parsers.dptech_standard import parse_dptech_standard  # noqa: E402
from aion.parsers.h3c_standard import parse_h3c_standard  # noqa: E402
from aion.parsers.huawei_standard import parse_huawei_standard  # noqa: E402
from aion.ssh.client import SSHError  # noqa: E402
from aion.vendors import get_plugin  # noqa: E402

_DAY = date(2026, 10, 10)
_DAY_ISO = _DAY.isoformat()
_FIXTURES = Path(__file__).resolve().parent / "fixtures"

# ``_text(outputs, "name")`` in a standard parser. Completeness is checked
# against this, not only "declared names exist in the command table".
class _RecordingOutputs(dict[str, str]):
    """Empty outputs that remember every logical name a parser asks for."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: set[str] = set()

    # dict.get is overloaded in typeshed; one plain signature is enough to record keys.
    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        self.asked.add(key)
        return super().get(key, default)

    def __bool__(self) -> bool:
        # output_text() returns early on falsy outputs; stay truthy so each
        # read reaches get().
        return True


def _runtime_reads(parse: Any) -> set[str]:
    outputs = _RecordingOutputs()
    parse(outputs)
    return set(outputs.asked)


_PARSER_READ_RE = re.compile(
    r"""_text\(\s*outputs\s*,\s*["']([A-Za-z0-9_]+)["']\s*\)"""
)
# Read for stack/HA/clock display. Not a command_failed section.
_NOT_SECTION_INPUTS = frozenset(
    {
        "clock",
        "css_status",
        "device",
        "ha",
        "ha_config",
        "irf",
        "irf_configuration",
        "stack",
    }
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _device(
    device_id: str,
    *,
    vendor: str = "Huawei",
    role: str = "access",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": device_id,
        "hostname": f"HOST-{device_id}",
        "management_ip": "10.0.0.1",
        "vendor": vendor,
        "device_type": "switch",
        "role": role,
        "tags": tags or [],
        "enabled": True,
    }


def _summary(profile: str, rows: list[tuple[str, str]]) -> dict[str, Any]:
    return {
        "profile": profile,
        "eligible_count": len(rows),
        "succeeded_count": sum(1 for _d, s in rows if s == "ok"),
        "failed_count": sum(1 for _d, s in rows if s == "fail"),
        "skipped_count": 0,
        "started_at": f"{_DAY_ISO} 02:30:00",
        "finished_at": f"{_DAY_ISO} 02:40:00",
        "devices": [
            {"device_id": d, "status": s, "message": "OK" if s == "ok" else "boom"}
            for d, s in rows
        ],
    }


def _basic_ok(day_dir: Path, device_id: str) -> None:
    dev = day_dir / device_id
    _write_json(dev / "meta_basic.json", {"profile": "basic", "success": True})
    _write_json(
        dev / "resources.json",
        {"cpu": {"system_cpu_usage_percent": 5.0}, "memory": {"memory_using_percent": 30.0}},
    )
    _write_json(dev / "config_backup.json", {"collected": True})


def _codes(rows: list[dict[str, Any]], device_id: str) -> list[str]:
    return [str(r.get("code")) for r in rows if r.get("device_id") == device_id]


class TestB1MetaStatusBackfill(unittest.TestCase):
    def _root(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def test_incomplete_standard_batch_core_meta_fail_is_p0_not_healthy(self) -> None:
        root = self._root()
        _write_json(
            root / "docs" / "device-inventory.json",
            [_device("core-1", role="core", tags=["critical"])],
        )
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("core-1", "ok")]))
        _basic_ok(day_dir, "core-1")
        _write_json(
            day_dir / "core-1" / "meta_standard.json",
            {"profile": "standard", "success": False, "error": "SSH connect failed after 3 attempt(s)"},
        )
        self.assertFalse((day_dir / "summary_standard.json").exists())

        analysis = analyze_day(load_day(_DAY, root=root))
        row = analysis["inspected"][0]
        self.assertEqual(row["basic_status"], "ok")
        self.assertEqual(row["basic_status_source"], "summary")
        self.assertEqual(row["standard_status"], "fail")
        self.assertEqual(row["standard_status_source"], "meta")
        self.assertEqual(row["outcome"], "risk")
        fails = [r for r in analysis["risks"] if r["code"] == "collect_fail"]
        self.assertEqual(len(fails), 1)
        self.assertEqual(fails[0]["severity"], "P0")
        self.assertIn("SSH connect failed", fails[0]["problem"])
        self.assertTrue(analysis["profiles"]["standard"]["incomplete"])
        self.assertEqual(analysis["risk_level"], "CRITICAL")

        analysis["parse_warnings"] = []
        _write_json(root / "reports" / _DAY_ISO / "analysis.json", analysis)
        rebuild_index(root, day=_DAY)
        for load_details in (False, True):
            summary = assemble_day(root, _DAY, load_details=load_details)
            device = summary.devices[0]
            self.assertEqual(device.standard_status, "fail")
            self.assertEqual(device.status, "collect_failed")
            self.assertNotEqual(summary.day_status, "healthy")

    def test_summary_row_still_wins_over_meta(self) -> None:
        root = self._root()
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1")])
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("sw-1", "ok")]))
        _basic_ok(day_dir, "sw-1")
        _write_json(day_dir / "summary_standard.json", _summary("standard", [("sw-1", "ok")]))
        _write_json(
            day_dir / "sw-1" / "meta_standard.json",
            {"profile": "standard", "success": False, "error": "later manual rerun"},
        )
        analysis = analyze_day(load_day(_DAY, root=root))
        row = analysis["inspected"][0]
        self.assertEqual(row["standard_status"], "ok")
        self.assertEqual(row["standard_status_source"], "summary")
        self.assertNotIn("collect_fail", _codes(analysis["risks"], "sw-1"))

    def test_meta_for_other_profile_is_ignored(self) -> None:
        root = self._root()
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1")])
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("sw-1", "ok")]))
        _basic_ok(day_dir, "sw-1")
        _write_json(
            day_dir / "sw-1" / "meta_standard.json",
            {"profile": "basic", "success": False},
        )
        analysis = analyze_day(load_day(_DAY, root=root))
        row = analysis["inspected"][0]
        self.assertEqual(row["standard_status"], "data")
        self.assertIsNone(row["standard_status_source"])
        self.assertNotIn("collect_fail", _codes(analysis["risks"], "sw-1"))

    def test_meta_without_bool_success_fails_closed(self) -> None:
        root = self._root()
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1")])
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("sw-1", "ok")]))
        _basic_ok(day_dir, "sw-1")
        _write_json(day_dir / "sw-1" / "meta_standard.json", {"profile": "standard"})
        analysis = analyze_day(load_day(_DAY, root=root))
        row = analysis["inspected"][0]
        self.assertEqual(row["standard_status"], "fail")
        fails = [r for r in analysis["risks"] if r["code"] == "collect_fail"]
        self.assertEqual(fails[0]["severity"], "P1")
        self.assertIn("meta_standard.json", fails[0]["problem"])


class TestB2CommandFailedVisibility(unittest.TestCase):
    def _root(self) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name)

    def test_parsers_declare_inputs_that_exist_in_command_tables(self) -> None:
        cases = (
            ("Huawei", "switch", parse_huawei_standard),
            ("H3C", "switch", parse_h3c_standard),
            ("DPtech", "switch", parse_dptech_standard),
            ("DPtech", "loadbalancer", parse_dptech_standard),
        )
        for vendor, dtype, parse in cases:
            with self.subTest(vendor=vendor, device_type=dtype):
                plugin = get_plugin(vendor)
                assert plugin is not None
                names = {c.name for c in plugin.commands("standard", dtype)}
                parsed = parse({})
                declared: dict[str, list[str]] = {}
                for key in ("environment", "alarms", "clock"):
                    declared.update(parsed[key]["inputs"])
                expected = {"power", "fans", "temperature", "alarms", "logs", "ntp"}
                if vendor == "Huawei":
                    expected.add("traps")
                self.assertEqual(set(declared), expected)
                if vendor == "Huawei":
                    self.assertEqual(declared["traps"], ["trapbuffer"])
                    self.assertNotIn("trapbuffer", declared["logs"])
                    self.assertNotIn("trapbuffer", declared["alarms"])
                covered = {name for inputs in declared.values() for name in inputs}
                for section, inputs in declared.items():
                    self.assertTrue(
                        set(inputs) <= names,
                        f"{vendor}/{dtype} {section} inputs {inputs} not in {sorted(names)}",
                    )
                module = inspect.getmodule(parse)
                assert module is not None
                reads = set(_PARSER_READ_RE.findall(inspect.getsource(module)))
                # A candidate chain reads ``_text(outputs, name)`` with a
                # variable name, which the source scan cannot see.
                reads |= _runtime_reads(parse)
                required = (reads & names) - _NOT_SECTION_INPUTS
                missing = required - covered
                self.assertEqual(
                    missing,
                    set(),
                    f"{vendor}/{dtype} parser reads {sorted(missing)} "
                    "but inputs do not declare them",
                )
                self.assertTrue(
                    covered <= reads,
                    f"{vendor}/{dtype} declares {sorted(covered - reads)} "
                    "without reading them",
                )

    def test_command_section_tags_match_unique_parser_inputs(self) -> None:
        """A command declared for one section carries that section tag.

        A command declared for several sections stays untagged. The series
        replace guard keys off this tag, so it cannot drift from the parser
        input tables.
        """
        cases = (
            ("Huawei", "switch", parse_huawei_standard),
            ("H3C", "switch", parse_h3c_standard),
            ("DPtech", "switch", parse_dptech_standard),
            ("DPtech", "loadbalancer", parse_dptech_standard),
        )
        for vendor, dtype, parse in cases:
            with self.subTest(vendor=vendor, device_type=dtype):
                plugin = get_plugin(vendor)
                assert plugin is not None
                commands = {c.name: c for c in plugin.commands("standard", dtype)}
                parsed = parse({})
                owners: dict[str, set[str]] = {}
                for blob in ("environment", "alarms", "clock"):
                    inputs = parsed[blob]["inputs"]
                    for section, names in inputs.items():
                        for name in names:
                            owners.setdefault(name, set()).add(section)
                for name, sections in owners.items():
                    command = commands[name]
                    if len(sections) == 1:
                        self.assertEqual(
                            command.section,
                            next(iter(sections)),
                            f"{vendor}/{dtype} {name}",
                        )
                    else:
                        self.assertIsNone(
                            command.section,
                            f"{vendor}/{dtype} {name} is shared by {sorted(sections)}",
                        )
                for command in commands.values():
                    if command.section is None:
                        continue
                    self.assertIn(
                        command.section,
                        owners.get(command.name, set()),
                        f"{vendor}/{dtype} {command.name} section {command.section}",
                    )

    def _collect_standard(self, root: Path, outputs: dict[str, Any]) -> None:
        inv = root / "inventory.json"
        _write_json(
            inv,
            [
                {
                    **_device("sw-1"),
                    "model": "S5720",
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
        )
        key = root / "dummy_key"
        key.write_text("x", encoding="utf-8")

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                value = outputs.get(command, "")
                if isinstance(value, Exception):
                    raise value
                return value

        with (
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
        self.assertTrue(result.success)

    def test_failed_section_commands_emit_command_failed_end_to_end(self) -> None:
        root = self._root()
        fixture = _FIXTURES / "huawei_s5720_standard"
        reject = "Error: Unrecognized command found at '^' position.\n"
        outputs: dict[str, Any] = {
            "display power": (fixture / "power.txt").read_text(encoding="utf-8"),
            "display fan": SSHError("Command idle-timed out after 60s without data", partial=""),
            "display environment": reject,
            "display temperature all": "Error:Too many parameters found at '^' position.\n",
            "display health": reject,
            "display alarm active": SSHError("Command idle-timed out after 60s without data"),
            "display logbuffer size 50": "",
            "display clock": (fixture / "clock.txt").read_text(encoding="utf-8"),
            "display ntp status": reject,
            "display ntp-service status": (fixture / "ntp.txt").read_text(encoding="utf-8"),
        }
        self._collect_standard(root, outputs)
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1")])
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("sw-1", "ok")]))
        _basic_ok(day_dir, "sw-1")
        _write_json(day_dir / "summary_standard.json", _summary("standard", [("sw-1", "ok")]))

        snapshot = load_day(_DAY, root=root)
        warnings = [
            w for w in collect_parse_warnings(snapshot) if w["code"] == "command_failed"
        ]
        messages = sorted(w["message"] for w in warnings)
        self.assertEqual(len(warnings), 3, messages)
        self.assertTrue(all(w["device_id"] == "sw-1" for w in warnings))
        self.assertTrue(any(m.startswith("风扇") and "idle-timed out" in m for m in messages))
        self.assertTrue(any(m.startswith("活跃告警") for m in messages))
        self.assertTrue(
            any(m.startswith("温度") and "temperature、health" in m for m in messages)
        )
        analysis = analyze_day(snapshot)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_no_command_failed_when_meta_not_success_or_inputs_absent(self) -> None:
        root = self._root()
        _write_json(root / "docs" / "device-inventory.json", [_device("a"), _device("b")])
        day_dir = root / "data" / _DAY_ISO
        failed_cmds = [{"name": "fan", "ok": False, "error": "timeout"}]
        _write_json(
            day_dir / "a" / "meta_standard.json",
            {"profile": "standard", "success": False, "commands": failed_cmds},
        )
        _write_json(
            day_dir / "a" / "environment.json",
            {"fans": {"source": None, "count": 0, "items": []}, "inputs": {"fans": ["fan"]}},
        )
        _write_json(
            day_dir / "b" / "meta_standard.json",
            {"profile": "standard", "success": True, "commands": failed_cmds},
        )
        _write_json(
            day_dir / "b" / "environment.json",
            {"fans": {"source": None, "count": 0, "items": []}},
        )
        warnings = collect_parse_warnings(load_day(_DAY, root=root))
        self.assertNotIn("command_failed", [w["code"] for w in warnings])

    def _collect(
        self,
        root: Path,
        vendor: str,
        outputs: dict[str, Any],
    ) -> None:
        inv = root / "inventory.json"
        _write_json(
            inv,
            [
                {
                    **_device("sw-1", vendor=vendor),
                    "model": "test",
                    "username": "nmclaw",
                    "ssh_port": 22,
                    "ssh_key": "nmclaw_rsa",
                }
            ],
        )
        key = root / "dummy_key"
        key.write_text("x", encoding="utf-8")

        class _FakeClient:
            def __init__(self, **_kwargs: object) -> None:
                pass

            def __enter__(self) -> "_FakeClient":
                return self

            def __exit__(self, *_exc: object) -> None:
                return None

            def run(self, command: str, timeout: float | None = None) -> str:
                value = outputs.get(command, "")
                if isinstance(value, Exception):
                    raise value
                return value

        with (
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
        self.assertTrue(result.success)

    def _ready(self, root: Path, vendor: str) -> Path:
        _write_json(
            root / "docs" / "device-inventory.json",
            [_device("sw-1", vendor=vendor)],
        )
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "summary_basic.json", _summary("basic", [("sw-1", "ok")]))
        _basic_ok(day_dir, "sw-1")
        _write_json(
            day_dir / "summary_standard.json",
            _summary("standard", [("sw-1", "ok")]),
        )
        return day_dir

    def _warnings(self, root: Path) -> list[dict[str, Any]]:
        return [
            w
            for w in collect_parse_warnings(load_day(_DAY, root=root))
            if w["code"] == "command_failed"
        ]

    def test_h3c_failed_fan_still_warns_when_environment_has_fan_text(self) -> None:
        """``environment`` is not a fan input. A successful temperature command
        must not hide a failed ``display fan``, even if that text contains a
        line ``_parse_fans`` could read.
        """
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {
                "display fan": timeout,
                "display environment": (
                    "Fan Frame 0 State: Normal\n"
                    "0 hotspot 1 35 0 80 97\n"
                ),
                "display power": "Power 1 State: Normal\n",
            },
        )
        day_dir = self._ready(root, "H3C")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertEqual(env["inputs"]["fans"], ["fan"])
        self.assertEqual(env["fans"]["count"], 0)
        self.assertIsNone(env["fans"]["source"])
        fan_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("风扇")]
        self.assertEqual(len(fan_msgs), 1, fan_msgs)
        self.assertIn("（fan", fan_msgs[0])
        self.assertNotIn("environment", fan_msgs[0])
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertNotIn("env_fan_fault", _codes(analysis["risks"], "sw-1"))

    def test_h3c_failed_fan_and_environment_warn_on_their_own_sections(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {"display fan": timeout, "display environment": timeout},
        )
        self._ready(root, "H3C")
        messages = [w["message"] for w in self._warnings(root)]
        fan_msgs = [m for m in messages if m.startswith("风扇")]
        temp_msgs = [m for m in messages if m.startswith("温度")]
        self.assertEqual(len(fan_msgs), 1, messages)
        self.assertIn("（fan", fan_msgs[0])
        self.assertNotIn("fan、environment", fan_msgs[0])
        self.assertEqual(len(temp_msgs), 1, messages)
        self.assertIn("environment", temp_msgs[0])

    def test_h3c_power_supply_fallback_suppresses_power_warning(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {
                "display power": timeout,
                "display power-supply": "Power 1 State: Normal\n",
                "display fan": "Fan Frame 0 State: Normal\n",
                "display environment": "0 hotspot 1 35 0 80 97\n",
            },
        )
        day_dir = self._ready(root, "H3C")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertEqual(env["power"]["source"], "power_supply")
        self.assertEqual(env["power"]["count"], 1)
        power_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("电源")]
        self.assertEqual(power_msgs, [])

    def test_h3c_power_inputs_both_failed_still_warn(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {
                "display power": timeout,
                "display power-supply": timeout,
                "display fan": "Fan Frame 0 State: Normal\n",
            },
        )
        self._ready(root, "H3C")
        power_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("电源")]
        self.assertEqual(len(power_msgs), 1, power_msgs)
        self.assertIn("power、power_supply", power_msgs[0])

    def test_dptech_environment_fan_fallback_suppresses_fan_warning(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment fan": timeout,
                "show environment power": "Power[1] status: Normal\n",
                "show environment": (
                    "Fan[1] status: Normal\n"
                    "1 board 40 41 42\n"
                ),
            },
        )
        day_dir = self._ready(root, "DPtech")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertEqual(env["inputs"]["fans"], ["fan", "environment"])
        self.assertEqual(env["fans"]["source"], "environment")
        self.assertGreaterEqual(env["fans"]["count"], 1)
        fan_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("风扇")]
        self.assertEqual(fan_msgs, [])
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertNotIn("env_fan_fault", _codes(analysis["risks"], "sw-1"))

    def test_dptech_fan_and_environment_both_failed_still_warn(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment fan": timeout,
                "show environment": timeout,
                "show environment power": "Power[1] status: Normal\n",
            },
        )
        self._ready(root, "DPtech")
        fan_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("风扇")]
        self.assertEqual(len(fan_msgs), 1, fan_msgs)
        self.assertIn("fan、environment", fan_msgs[0])

    def test_huawei_health_fallback_suppresses_temperature_warning(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "Huawei",
            {
                "display temperature all": timeout,
                "display health": "0 NA 1 Normal 35\n",
                "display fan": "0 1 Present Normal 30% Auto\n",
                "display power": "PWR1 Present AC Supply\n",
            },
        )
        day_dir = self._ready(root, "Huawei")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertEqual(env["temperature"]["source"], "health")
        self.assertGreaterEqual(env["temperature"]["count"], 1)
        temp_msgs = [w["message"] for w in self._warnings(root) if w["message"].startswith("温度")]
        self.assertEqual(temp_msgs, [])

    def test_h3c_empty_power_and_failed_power_supply_warns(self) -> None:
        """Ok empty ``power`` is not a usable read. The parser falls through
        to ``power_supply``; when that command failed, the section was not
        evaluated. An ok empty log buffer stays "no logs".
        """
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {
                "display power": "",
                "display power-supply": timeout,
                "display fan": "Fan Frame 0 State: Normal\n",
                "display environment": "0 hotspot 1 35 0 80 97\n",
                "display logbuffer size 50": "",
            },
        )
        day_dir = self._ready(root, "H3C")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["power"]["source"])
        self.assertEqual(env["power"]["count"], 0)
        warnings = collect_parse_warnings(load_day(_DAY, root=root))
        power_msgs = [
            w["message"]
            for w in warnings
            if w["code"] == "command_failed" and w["message"].startswith("电源")
        ]
        self.assertEqual(len(power_msgs), 1, power_msgs)
        self.assertIn("power 成功但为空", power_msgs[0])
        self.assertIn("power_supply 失败", power_msgs[0])
        self.assertIn("idle-timed out", power_msgs[0])
        self.assertFalse(
            any(
                w["code"] == "environment_unparsed" and "电源" in w["message"]
                for w in warnings
            )
        )
        self.assertFalse(
            any(w["code"] == "command_failed" and w["message"].startswith("近期日志") for w in warnings)
        )
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_huawei_empty_temperature_and_failed_health_warns(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "Huawei",
            {
                "display temperature all": "",
                "display health": timeout,
                "display fan": "0 1 Present Normal 30% Auto\n",
                "display power": "PWR1 Present AC Supply\n",
                "display logbuffer size 50": "",
            },
        )
        day_dir = self._ready(root, "Huawei")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["temperature"]["source"])
        self.assertEqual(env["temperature"]["count"], 0)
        temp_msgs = [
            w["message"] for w in self._warnings(root) if w["message"].startswith("温度")
        ]
        self.assertEqual(len(temp_msgs), 1, temp_msgs)
        self.assertIn("temperature 成功但为空", temp_msgs[0])
        self.assertIn("health 失败", temp_msgs[0])
        log_msgs = [
            w["message"] for w in self._warnings(root) if w["message"].startswith("近期日志")
        ]
        self.assertEqual(log_msgs, [])

    def test_dptech_empty_power_and_failed_environment_warns(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment power": "",
                "show environment": timeout,
                "show environment fan": "Fan[1] status: Normal\n",
            },
        )
        day_dir = self._ready(root, "DPtech")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["power"]["source"])
        self.assertEqual(env["fans"]["source"], "fan")
        messages = [w["message"] for w in self._warnings(root)]
        power_msgs = [m for m in messages if m.startswith("电源")]
        fan_msgs = [m for m in messages if m.startswith("风扇")]
        self.assertEqual(len(power_msgs), 1, messages)
        self.assertIn("power 成功但为空", power_msgs[0])
        self.assertIn("environment 失败", power_msgs[0])
        self.assertEqual(fan_msgs, [])

    def test_dptech_empty_fan_and_failed_environment_warns(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment fan": "",
                "show environment": timeout,
                "show environment power": "Power[1] status: Normal\n",
            },
        )
        self._ready(root, "DPtech")
        messages = [w["message"] for w in self._warnings(root)]
        fan_msgs = [m for m in messages if m.startswith("风扇")]
        power_msgs = [m for m in messages if m.startswith("电源")]
        self.assertEqual(len(fan_msgs), 1, messages)
        self.assertIn("fan 成功但为空", fan_msgs[0])
        self.assertIn("environment 失败", fan_msgs[0])
        self.assertEqual(power_msgs, [])

    def test_empty_success_and_no_info_notice_are_not_command_failed(self) -> None:
        """Empty success of the command the parser reads, and a no-info
        notice, stay unevaluated-without-a-warning. A failed sibling does
        not turn that into ``command_failed``.
        """
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        cases = (
            {"display power": "", "display power-supply": ""},
            {
                "display power": "There is no power information.\n",
                "display power-supply": timeout,
            },
            {"display power": timeout, "display power-supply": ""},
        )
        for outputs in cases:
            root = self._root()
            self._collect(
                root,
                "H3C",
                {
                    **outputs,
                    "display fan": "Fan Frame 0 State: Normal\n",
                    "display environment": "0 hotspot 1 35 0 80 97\n",
                    "display logbuffer size 50": "",
                },
            )
            self._ready(root, "H3C")
            power_msgs = [
                w["message"] for w in self._warnings(root) if w["message"].startswith("电源")
            ]
            self.assertEqual(power_msgs, [], outputs)
            log_msgs = [
                w["message"]
                for w in self._warnings(root)
                if w["message"].startswith("近期日志")
            ]
            self.assertEqual(log_msgs, [], outputs)

    def _meta_commands(self, day_dir: Path) -> dict[str, dict[str, Any]]:
        meta = json.loads(
            (day_dir / "sw-1" / "meta_standard.json").read_text(encoding="utf-8")
        )
        return {str(row["name"]): row for row in meta["commands"]}

    def test_h3c_whitespace_power_and_failed_power_supply_warns(self) -> None:
        """Ok whitespace is not payload. ``bytes`` stays the raw length.

        ``display power`` returning ``"  \\r\\n"`` is ``ok`` with ``bytes > 0``
        and ``nonblank`` false. The parser falls through; a failed
        ``power_supply`` must emit ``command_failed``.
        """
        root = self._root()
        blank = "  \r\n"
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "H3C",
            {
                "display power": blank,
                "display power-supply": timeout,
                "display fan": "Fan Frame 0 State: Normal\n",
                "display environment": "0 hotspot 1 35 0 80 97\n",
                "display logbuffer size 50": "",
            },
        )
        day_dir = self._ready(root, "H3C")
        power_cmd = self._meta_commands(day_dir)["power"]
        self.assertTrue(power_cmd["ok"])
        self.assertEqual(power_cmd["bytes"], len(blank.encode("utf-8")))
        self.assertGreater(power_cmd["bytes"], 0)
        self.assertIs(power_cmd["nonblank"], False)
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["power"]["source"])
        self.assertEqual(env["power"]["count"], 0)
        warnings = collect_parse_warnings(load_day(_DAY, root=root))
        power_msgs = [
            w["message"]
            for w in warnings
            if w["code"] == "command_failed" and w["message"].startswith("电源")
        ]
        self.assertEqual(len(power_msgs), 1, power_msgs)
        self.assertIn("power 成功但为空", power_msgs[0])
        self.assertIn("power_supply 失败", power_msgs[0])
        self.assertIn("idle-timed out", power_msgs[0])
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_h3c_whitespace_power_and_successful_power_supply_is_silent(self) -> None:
        root = self._root()
        self._collect(
            root,
            "H3C",
            {
                "display power": "  \r\n",
                "display power-supply": "Power 1 State: Normal\n",
                "display fan": "Fan Frame 0 State: Normal\n",
                "display environment": "0 hotspot 1 35 0 80 97\n",
            },
        )
        day_dir = self._ready(root, "H3C")
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertEqual(env["power"]["source"], "power_supply")
        self.assertEqual(env["power"]["count"], 1)
        power_msgs = [
            w["message"] for w in self._warnings(root) if w["message"].startswith("电源")
        ]
        self.assertEqual(power_msgs, [])

    def test_huawei_whitespace_temperature_and_failed_health_warns(self) -> None:
        root = self._root()
        blank = " \t\r\n"
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "Huawei",
            {
                "display temperature all": blank,
                "display health": timeout,
                "display fan": "0 1 Present Normal 30% Auto\n",
                "display power": "PWR1 Present AC Supply\n",
            },
        )
        day_dir = self._ready(root, "Huawei")
        temp_cmd = self._meta_commands(day_dir)["temperature"]
        self.assertTrue(temp_cmd["ok"])
        self.assertEqual(temp_cmd["bytes"], len(blank.encode("utf-8")))
        self.assertIs(temp_cmd["nonblank"], False)
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["temperature"]["source"])
        self.assertEqual(env["temperature"]["count"], 0)
        temp_msgs = [
            w["message"] for w in self._warnings(root) if w["message"].startswith("温度")
        ]
        self.assertEqual(len(temp_msgs), 1, temp_msgs)
        self.assertIn("temperature 成功但为空", temp_msgs[0])
        self.assertIn("health 失败", temp_msgs[0])

    def test_dptech_whitespace_power_and_failed_environment_warns(self) -> None:
        root = self._root()
        blank = "  \r\n"
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment power": blank,
                "show environment": timeout,
                "show environment fan": "Fan[1] status: Normal\n",
            },
        )
        day_dir = self._ready(root, "DPtech")
        power_cmd = self._meta_commands(day_dir)["power"]
        self.assertEqual(power_cmd["bytes"], len(blank.encode("utf-8")))
        self.assertIs(power_cmd["nonblank"], False)
        env = json.loads(
            (day_dir / "sw-1" / "environment.json").read_text(encoding="utf-8")
        )
        self.assertIsNone(env["power"]["source"])
        self.assertEqual(env["fans"]["source"], "fan")
        messages = [w["message"] for w in self._warnings(root)]
        power_msgs = [m for m in messages if m.startswith("电源")]
        fan_msgs = [m for m in messages if m.startswith("风扇")]
        self.assertEqual(len(power_msgs), 1, messages)
        self.assertIn("power 成功但为空", power_msgs[0])
        self.assertIn("environment 失败", power_msgs[0])
        self.assertEqual(fan_msgs, [])

    def test_dptech_whitespace_fan_and_failed_environment_warns(self) -> None:
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "DPtech",
            {
                "show environment fan": "  \r\n",
                "show environment": timeout,
                "show environment power": "Power[1] status: Normal\n",
            },
        )
        self._ready(root, "DPtech")
        fan_cmd = self._meta_commands(root / "data" / _DAY_ISO)["fan"]
        self.assertIs(fan_cmd["nonblank"], False)
        self.assertGreater(fan_cmd["bytes"], 0)
        messages = [w["message"] for w in self._warnings(root)]
        fan_msgs = [m for m in messages if m.startswith("风扇")]
        power_msgs = [m for m in messages if m.startswith("电源")]
        self.assertEqual(len(fan_msgs), 1, messages)
        self.assertIn("fan 成功但为空", fan_msgs[0])
        self.assertIn("environment 失败", fan_msgs[0])
        self.assertEqual(power_msgs, [])

    def test_whitespace_only_selected_command_is_not_command_failed(self) -> None:
        """Blank output on the command the parser actually reads stays silent.

        Both power commands whitespace, and a whitespace log buffer, are
        legitimate empty reads. A no-info notice is non-blank text and also
        stays silent when the fallback failed.
        """
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        cases = (
            {
                "display power": "  \r\n",
                "display power-supply": " \n",
                "display logbuffer size 50": " \t\r\n",
            },
            {
                "display power": "There is no power information.\n",
                "display power-supply": timeout,
                "display logbuffer size 50": "",
            },
        )
        for outputs in cases:
            root = self._root()
            self._collect(
                root,
                "H3C",
                {
                    **outputs,
                    "display fan": "Fan Frame 0 State: Normal\n",
                    "display environment": "0 hotspot 1 35 0 80 97\n",
                },
            )
            self._ready(root, "H3C")
            power_msgs = [
                w["message"] for w in self._warnings(root) if w["message"].startswith("电源")
            ]
            log_msgs = [
                w["message"]
                for w in self._warnings(root)
                if w["message"].startswith("近期日志")
            ]
            self.assertEqual(power_msgs, [], outputs)
            self.assertEqual(log_msgs, [], outputs)

    def test_legacy_meta_without_nonblank_keeps_bytes_rule(self) -> None:
        """Missing ``nonblank`` must not reclassify historical meta.

        ``bytes > 0`` still covers a failed fallback. ``bytes == 0`` still
        warns. Missing ``bytes`` still treats ``ok`` as usable.
        """
        root = self._root()
        _write_json(
            root / "docs" / "device-inventory.json",
            [_device("wide"), _device("empty"), _device("legacy")],
        )
        day_dir = root / "data" / _DAY_ISO
        env = {
            "power": {"source": None, "count": 0, "items": []},
            "inputs": {"power": ["power", "power_supply"]},
        }
        _write_json(
            day_dir / "wide" / "meta_standard.json",
            {
                "profile": "standard",
                "success": True,
                "commands": [
                    {"name": "power", "ok": True, "bytes": 4},
                    {"name": "power_supply", "ok": False, "error": "timeout", "bytes": 0},
                ],
            },
        )
        _write_json(day_dir / "wide" / "environment.json", env)
        _write_json(
            day_dir / "empty" / "meta_standard.json",
            {
                "profile": "standard",
                "success": True,
                "commands": [
                    {"name": "power", "ok": True, "bytes": 0},
                    {"name": "power_supply", "ok": False, "error": "timeout", "bytes": 0},
                ],
            },
        )
        _write_json(day_dir / "empty" / "environment.json", env)
        _write_json(
            day_dir / "legacy" / "meta_standard.json",
            {
                "profile": "standard",
                "success": True,
                "commands": [
                    {"name": "power", "ok": True},
                    {"name": "power_supply", "ok": False, "error": "timeout"},
                ],
            },
        )
        _write_json(day_dir / "legacy" / "environment.json", env)
        warned = {
            w["device_id"]
            for w in collect_parse_warnings(load_day(_DAY, root=root))
            if w["code"] == "command_failed"
        }
        self.assertNotIn("wide", warned)
        self.assertIn("empty", warned)
        self.assertNotIn("legacy", warned)

    def test_huawei_failed_trapbuffer_warns_when_alarm_and_log_succeed(self) -> None:
        """``trapbuffer`` is not covered by a successful ``alarm_active`` or
        ``logbuffer``, including when those two returned no text.
        """
        root = self._root()
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        self._collect(
            root,
            "Huawei",
            {
                "display alarm active": "",
                "display logbuffer size 50": "",
                "display trapbuffer size 50": timeout,
                "display fan": "0 1 Present Normal 30% Auto\n",
                "display power": "PWR1 Present AC Supply\n",
            },
        )
        day_dir = self._ready(root, "Huawei")
        alarms = json.loads(
            (day_dir / "sw-1" / "alarms.json").read_text(encoding="utf-8")
        )
        self.assertEqual(alarms["inputs"]["traps"], ["trapbuffer"])
        self.assertEqual(alarms["inputs"]["alarms"], ["alarm_active"])
        self.assertEqual(alarms["inputs"]["logs"], ["logbuffer"])
        self.assertEqual(alarms["trap_count"], 0)
        trap_cmd = self._meta_commands(day_dir)["trapbuffer"]
        self.assertFalse(trap_cmd["ok"])
        warnings = self._warnings(root)
        trap_msgs = [w["message"] for w in warnings if w["message"].startswith("Trap 缓冲")]
        self.assertEqual(len(trap_msgs), 1, [w["message"] for w in warnings])
        self.assertIn("trapbuffer", trap_msgs[0])
        self.assertIn("idle-timed out", trap_msgs[0])
        self.assertNotIn("alarm_active", trap_msgs[0])
        self.assertNotIn("logbuffer", trap_msgs[0])
        self.assertFalse(any(w["message"].startswith("活跃告警") for w in warnings))
        self.assertFalse(any(w["message"].startswith("近期日志") for w in warnings))
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)

    def test_huawei_empty_or_blank_trapbuffer_success_is_silent(self) -> None:
        """A successful empty or whitespace-only trapbuffer is no traps, not
        a failed command. It also does not hide a failed sibling section.
        """
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        cases = (
            {"display trapbuffer size 50": "", "display alarm active": "", "display logbuffer size 50": ""},
            {
                "display trapbuffer size 50": "  \r\n",
                "display alarm active": "NO alarm\n",
                "display logbuffer size 50": "",
            },
            {
                "display trapbuffer size 50": "",
                "display alarm active": timeout,
                "display logbuffer size 50": "",
            },
        )
        for outputs in cases:
            root = self._root()
            self._collect(
                root,
                "Huawei",
                {
                    **outputs,
                    "display fan": "0 1 Present Normal 30% Auto\n",
                    "display power": "PWR1 Present AC Supply\n",
                },
            )
            self._ready(root, "Huawei")
            warnings = self._warnings(root)
            trap_msgs = [w["message"] for w in warnings if w["message"].startswith("Trap 缓冲")]
            self.assertEqual(trap_msgs, [], outputs)
            alarm_failed = isinstance(outputs["display alarm active"], Exception)
            alarm_msgs = [w["message"] for w in warnings if w["message"].startswith("活跃告警")]
            if alarm_failed:
                self.assertEqual(len(alarm_msgs), 1, [w["message"] for w in warnings])
                self.assertIn("alarm_active", alarm_msgs[0])
                self.assertNotIn("trapbuffer", alarm_msgs[0])
            else:
                self.assertEqual(alarm_msgs, [], outputs)

    def test_huawei_trapbuffer_and_siblings_do_not_mask_each_other(self) -> None:
        timeout = SSHError("Command idle-timed out after 60s without data", partial="")
        trap_line = "#Aug 14 2026 14:31:23+08:00 SW %%01SNMP/4/TRAP: ok\n"
        cases = (
            (
                "trap-and-alarm-fail",
                {
                    "display trapbuffer size 50": timeout,
                    "display alarm active": timeout,
                    "display logbuffer size 50": "",
                },
                {"Trap 缓冲", "活跃告警"},
            ),
            (
                "trap-and-log-fail",
                {
                    "display trapbuffer size 50": timeout,
                    "display alarm active": "",
                    "display logbuffer size 50": timeout,
                },
                {"Trap 缓冲", "近期日志"},
            ),
            (
                "trap-ok-alarm-fail",
                {
                    "display trapbuffer size 50": trap_line,
                    "display alarm active": timeout,
                    "display logbuffer size 50": "",
                },
                {"活跃告警"},
            ),
            (
                "all-three-fail",
                {
                    "display trapbuffer size 50": timeout,
                    "display alarm active": timeout,
                    "display logbuffer size 50": timeout,
                },
                {"Trap 缓冲", "活跃告警", "近期日志"},
            ),
        )
        for name, outputs, expected_prefixes in cases:
            root = self._root()
            self._collect(
                root,
                "Huawei",
                {
                    **outputs,
                    "display fan": "0 1 Present Normal 30% Auto\n",
                    "display power": "PWR1 Present AC Supply\n",
                },
            )
            self._ready(root, "Huawei")
            warnings = self._warnings(root)
            prefixes = {w["message"].split("采集", 1)[0] for w in warnings}
            self.assertEqual(prefixes, expected_prefixes, name)
            for warning in warnings:
                message = warning["message"]
                if message.startswith("Trap 缓冲"):
                    self.assertIn("trapbuffer", message)
                    self.assertNotIn("alarm_active", message)
                    self.assertNotIn("logbuffer", message)
                elif message.startswith("活跃告警"):
                    self.assertIn("alarm_active", message)
                    self.assertNotIn("trapbuffer", message)
                elif message.startswith("近期日志"):
                    self.assertIn("logbuffer", message)
                    self.assertNotIn("trapbuffer", message)

    def test_huawei_trapbuffer_legacy_meta_without_nonblank(self) -> None:
        """Missing ``nonblank`` keeps the bytes rule for the trap section.

        ``bytes > 0`` still counts as payload. ``bytes == 0`` on an ok
        command is an empty success, not a failure. ``ok=false`` still warns
        when alarm and log succeeded.
        """
        root = self._root()
        alarms = {
            "active_count": 0,
            "trap_count": 0,
            "log_count": 0,
            "inputs": {
                "alarms": ["alarm_active"],
                "traps": ["trapbuffer"],
                "logs": ["logbuffer"],
            },
        }
        devices = {
            "payload": [("trapbuffer", True, 120), ("alarm_active", True, 0), ("logbuffer", True, 40)],
            "empty": [("trapbuffer", True, 0), ("alarm_active", True, 8), ("logbuffer", True, 8)],
            "failed": [("trapbuffer", False, 0), ("alarm_active", True, 8), ("logbuffer", True, 8)],
        }
        _write_json(
            root / "docs" / "device-inventory.json",
            [_device(device_id) for device_id in devices],
        )
        day_dir = root / "data" / _DAY_ISO
        for device_id, rows in devices.items():
            _write_json(
                day_dir / device_id / "meta_standard.json",
                {
                    "profile": "standard",
                    "success": True,
                    "commands": [
                        {"name": name, "ok": ok, "bytes": nbytes, "error": "" if ok else "timeout"}
                        for name, ok, nbytes in rows
                    ],
                },
            )
            _write_json(day_dir / device_id / "alarms.json", alarms)
        warned = {
            w["device_id"]: w["message"]
            for w in collect_parse_warnings(load_day(_DAY, root=root))
            if w["code"] == "command_failed"
        }
        self.assertNotIn("payload", warned)
        self.assertNotIn("empty", warned)
        self.assertIn("failed", warned)
        self.assertTrue(warned["failed"].startswith("Trap 缓冲"))
        self.assertIn("trapbuffer", warned["failed"])
        self.assertNotIn("alarm_active", warned["failed"])


def _h3c_line(ts: datetime, body: str) -> str:
    return f"%{ts.strftime('%b')} {ts.day} {ts.strftime('%H:%M:%S')}:000 {ts.year} SW {body}"


class TestB3RecentLogEvents(unittest.TestCase):
    def test_h3c_oldest_first_buffer_keeps_newest_events(self) -> None:
        now = datetime(2026, 10, 10, 12, 0, 0, tzinfo=DEFAULT_TZ)
        lines = [
            _h3c_line(now - timedelta(hours=10 - i), f"SHELL/6/SHELL_CMD: -User=nmclaw; Command is display {i}")
            for i in range(9)
        ]
        newest = _h3c_line(
            now - timedelta(minutes=5),
            "IFNET/3/PHY_UPDOWN: Physical state on the interface GigabitEthernet1/0/5 changed to down.",
        )
        lines.append(newest)
        alarms = parse_h3c_standard({"logbuffer": "\n".join(lines)}, now=now)["alarms"]
        self.assertEqual(alarms["recent_log_last_24h_count"], 10)
        self.assertEqual(len(alarms["recent_log_sample"]), 8)
        self.assertEqual(alarms["recent_log_sample"][0], newest)
        self.assertEqual(len(alarms["recent_log_events"]), 10)
        self.assertEqual(alarms["recent_log_events"][0], newest)

    def test_filter_recent_lines_orders_newest_first_and_caps_events(self) -> None:
        ref = datetime(2026, 10, 10, 12, 0, 0, tzinfo=DEFAULT_TZ)
        stamps = {f"line-{i}": ref - timedelta(minutes=i) for i in range(5)}
        stamps["old"] = ref - timedelta(days=2)
        ordered_in = ["old", "line-4", "line-2", "line-0", "line-3", "line-1"]
        recent = filter_recent_lines(
            ordered_in, stamps.get, ref, sample_limit=2, event_limit=4
        )
        self.assertEqual(recent.time_filter, "parsed")
        self.assertEqual(recent.count, 5)
        self.assertEqual(recent.sample, ["line-0", "line-1"])
        self.assertEqual(recent.events, ["line-0", "line-1", "line-2", "line-3"])

    def test_risk_engine_reads_events_beyond_display_sample(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1", vendor="H3C")])
        day_dir = root / "data" / _DAY_ISO
        noise = [f"%Oct 10 0{i}:00:00:000 2026 SW SHELL/6/SHELL_CMD: cmd {i}" for i in range(8)]
        port_down = (
            "%Oct 10 09:00:00:000 2026 SW IFNET/3/PHY_UPDOWN: Physical state on the "
            "interface GigabitEthernet1/0/5 changed to down."
        )
        _write_json(
            day_dir / "sw-1" / "alarms.json",
            {
                "active_count": 0,
                "active_sample": [],
                "recent_log_sample": noise,
                "recent_log_events": noise + [port_down],
                "time_filter": "parsed",
                "log_count": 9,
            },
        )
        _write_json(day_dir / "sw-1" / "config_backup.json", {"collected": True})
        analysis = analyze_day(load_day(_DAY, root=root))
        self.assertIn("alarm_port_down", _codes(analysis["risks"], "sw-1"))


class TestB4HuaweiFanState(unittest.TestCase):
    _HEADER = (
        "-------------------------------------------------------------------------\n"
        " Slot  FanID   Online    Status    Speed     Mode     Airflow\n"
        "-------------------------------------------------------------------------\n"
    )

    def test_s5720_fixture_state_is_kept(self) -> None:
        text = (_FIXTURES / "huawei_s5720_standard" / "fan.txt").read_text(encoding="utf-8")
        fans = parse_huawei_standard({"fan": text})["environment"]["fans"]
        self.assertEqual(fans["items"][0]["state"], "Normal")

    def test_s12700e_rows_have_no_state(self) -> None:
        text = (_FIXTURES / "huawei_s12700e_standard" / "fan.txt").read_text(encoding="utf-8")
        fans = parse_huawei_standard({"fan": text})["environment"]["fans"]
        self.assertGreater(fans["count"], 0)
        self.assertTrue(all(item["state"] is None for item in fans["items"]))

    def test_abnormal_s5720_fan_emits_env_fan_fault(self) -> None:
        text = self._HEADER + " 0     1       Present   Abnormal  30%       Auto     Side-to-Side\n"
        environment = parse_huawei_standard({"fan": text})["environment"]
        self.assertEqual(environment["fans"]["items"][0]["state"], "Abnormal")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_json(root / "docs" / "device-inventory.json", [_device("sw-1")])
        day_dir = root / "data" / _DAY_ISO
        _write_json(day_dir / "sw-1" / "environment.json", environment)
        _write_json(day_dir / "sw-1" / "config_backup.json", {"collected": True})
        analysis = analyze_day(load_day(_DAY, root=root))
        fan = [r for r in analysis["risks"] if r["code"] == "env_fan_fault"]
        self.assertEqual(len(fan), 1)
        self.assertEqual(fan[0]["severity"], "P1")
        self.assertIn("0/FAN1", fan[0]["problem"])


if __name__ == "__main__":
    unittest.main()
