"""LAN-157: H3C releases with no current-alarm command.

S5120-EI Release 2202P06, S5120-SI Release 1513P62 and S5130S-HI Release
6113 reject ``display alarm``. Their official command references have no
other current-alarm command. These releases are registered as confirmed
unsupported. Collect still runs ``display alarm`` and marks the row
``unsupported`` only when the CLI rejects it. The report then shows
``capability_unsupported`` instead of ``command_failed``. A timeout, an
unregistered release, or old meta keeps ``command_failed``. Neither state
is normal and neither one deducts points.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.load_day import collect_parse_warnings  # noqa: E402
from aion.cli_reject import cli_rejected_message  # noqa: E402
from aion.collect import collect_one  # noqa: E402
from aion.parsers.h3c_standard import parse_h3c_standard  # noqa: E402
from aion.profiles.capabilities import (  # noqa: E402
    confirmed_unsupported,
    confirmed_unsupported_names,
)
from aion.profiles.standard import get_standard_commands  # noqa: E402
from aion.ssh.client import SSHError  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_DAY = date(2026, 11, 1)

# Inventory model and same-day identity software of the five devices.
_PRODUCTION = (
    ("S5120-28C-EI", "5.20, Release 2202P06", "h3c_s5120ei_standard"),
    ("S5120-52C-EI", "5.20, Release 2202P06", "h3c_s5120ei_standard"),
    ("S5120-52P-SI", "5.20, Release 1513P62", "h3c_s5120si_standard"),
    ("S5130S-52S-HI", "7.1.070, Release 6113", "h3c_s5130s_standard"),
)


def _read(folder: str, name: str) -> str:
    return (_FIXTURES / folder / name).read_text(encoding="utf-8")


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _device(model: str) -> dict[str, Any]:
    return {
        "id": "sw-1",
        "hostname": "HOST-sw-1",
        "management_ip": "10.0.0.14",
        "vendor": "H3C",
        "device_type": "switch",
        "model": model,
        "role": "access",
        "enabled": True,
        "username": "nmclaw",
        "ssh_port": 22,
        "ssh_key": "nmclaw_rsa",
    }


def _collect(
    model: str,
    software: str,
    *,
    alarm_reply: str | None,
) -> Path:
    """Run standard collect against a fake H3C client.

    ``alarm_reply`` None makes ``display alarm`` raise a timeout.
    """
    root = Path(tempfile.mkdtemp())
    inv = root / "inventory.json"
    device = _device(model)
    _write_json(inv, [device])
    key = root / "dummy_key"
    key.write_text("x", encoding="utf-8")
    _write_json(
        root / "data" / _DAY.isoformat() / "sw-1" / "identity.json",
        {"software_version": software},
    )

    class _FakeClient:
        def __init__(self, **_kwargs: object) -> None:
            pass

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def run(self, command: str, timeout: float | None = None) -> str:
            _ = timeout
            if command == "display alarm":
                if alarm_reply is None:
                    raise SSHError("Command timed out after 60s: display alarm")
                return alarm_reply
            if command == "display clock":
                return "16:38:34 bj Sun 11/01/2026\n"
            return ""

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
    assert result.success, result.message
    # Basic would write the backup record. Without it backup_missing deducts.
    _write_json(
        root / "data" / _DAY.isoformat() / "sw-1" / "config_backup.json",
        {"collected": True},
    )
    # load_day reads the repo-style inventory path.
    _write_json(root / "docs" / "device-inventory.json", [device])
    return root


def _meta(root: Path) -> dict[str, Any]:
    path = root / "data" / _DAY.isoformat() / "sw-1" / "meta_standard.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _alarm_row(root: Path) -> dict[str, Any]:
    return next(row for row in _meta(root)["commands"] if row["name"] == "alarm")


def _alarm_warnings(root: Path) -> list[dict[str, Any]]:
    snapshot = load_day(_DAY, root=root)
    return [
        row
        for row in collect_parse_warnings(snapshot)
        if row.get("device_id") == "sw-1" and str(row.get("message", "")).startswith("活跃告警")
    ]


def _analysis(root: Path) -> dict[str, Any]:
    snapshot = load_day(_DAY, root=root)
    analysis = analyze_day(snapshot)
    analysis["parse_warnings"] = collect_parse_warnings(snapshot)
    return analysis


class TestRegistry(unittest.TestCase):
    def test_production_releases_are_registered(self) -> None:
        for model, software, _folder in _PRODUCTION:
            with self.subTest(model=model):
                self.assertEqual(
                    confirmed_unsupported_names("H3C", model, software),
                    frozenset({"alarm"}),
                )

    def test_entries_name_a_manual(self) -> None:
        for entry in confirmed_unsupported():
            with self.subTest(entry=entry):
                self.assertTrue(entry.basis.strip())
                self.assertEqual(entry.section, "alarms")

    def test_other_release_model_or_vendor_does_not_match(self) -> None:
        cases = (
            ("H3C", "S5120-28C-EI", "5.20, Release 2210"),
            ("H3C", "S5120-28C-EI", None),
            ("H3C", "S5120-28C-EI", "   "),
            ("H3C", "S10506", "5.20, Release 2202P06"),
            ("H3C", "S5130S-52S-HI", "5.20, Release 2202P06"),
            ("H3C", "S51200-28C-EI", "5.20, Release 2202P06"),
            ("Huawei", "S5120-28C-EI", "5.20, Release 2202P06"),
            ("H3C", None, "7.1.070, Release 6113"),
        )
        for vendor, model, software in cases:
            with self.subTest(vendor=vendor, model=model, software=software):
                self.assertEqual(
                    confirmed_unsupported_names(vendor, model, software), frozenset()
                )

    def test_registry_does_not_edit_the_command_table(self) -> None:
        generic = get_standard_commands("H3C")
        for model, software, _folder in _PRODUCTION:
            with self.subTest(model=model):
                table = get_standard_commands("H3C", model=model, software=software)
                self.assertEqual(table, generic)
                alarm = next(c for c in table if c.name == "alarm")
                self.assertEqual(alarm.command, "display alarm")


class TestFixtures(unittest.TestCase):
    def test_fixture_is_a_cli_reject_and_unevaluated(self) -> None:
        for _model, _software, folder in _PRODUCTION:
            with self.subTest(folder=folder):
                text = _read(folder, "alarm.txt")
                self.assertEqual(
                    cli_rejected_message(text),
                    "% Unrecognized command found at '^' position.",
                )
                # Collect never hands a rejected output to the parser.
                alarms = parse_h3c_standard({})["alarms"]
                self.assertEqual(alarms["alarm_outcome"], "unevaluated")
                self.assertEqual(alarms["inputs"]["alarms"], ["alarm"])


class TestCollectAndReport(unittest.TestCase):
    def test_rejected_registered_release_is_capability_unsupported(self) -> None:
        for model, software, folder in _PRODUCTION:
            with self.subTest(model=model):
                root = _collect(model, software, alarm_reply=_read(folder, "alarm.txt"))
                row = _alarm_row(root)
                self.assertFalse(row["ok"])
                self.assertTrue(row["unsupported"])
                others = [r for r in _meta(root)["commands"] if r["name"] != "alarm"]
                self.assertTrue(others)
                self.assertFalse(any(r["unsupported"] for r in others))
                warnings = _alarm_warnings(root)
                self.assertEqual(len(warnings), 1, warnings)
                self.assertEqual(warnings[0]["code"], "capability_unsupported")
                self.assertEqual(warnings[0]["file"], "meta_standard.json")
                self.assertIn("已确认不支持", warnings[0]["message"])
                self.assertIn("未评估", warnings[0]["message"])
                self.assertIn("不得当作正常", warnings[0]["message"])
                self.assertIn("Unrecognized command", warnings[0]["message"])

    def test_unsupported_is_not_normal_and_does_not_deduct(self) -> None:
        root = _collect(
            "S5120-28C-EI",
            "5.20, Release 2202P06",
            alarm_reply=_read("h3c_s5120ei_standard", "alarm.txt"),
        )
        analysis = _analysis(root)
        self.assertEqual(sum(r["deduction"] for r in analysis["risks"]), 0)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")
        self.assertEqual(analysis["counts"]["parse_warning_devices"], 1)

    def test_timeout_on_registered_release_stays_command_failed(self) -> None:
        root = _collect("S5120-28C-EI", "5.20, Release 2202P06", alarm_reply=None)
        row = _alarm_row(root)
        self.assertFalse(row["ok"])
        self.assertFalse(row["unsupported"])
        warnings = _alarm_warnings(root)
        self.assertEqual([w["code"] for w in warnings], ["command_failed"], warnings)
        self.assertIn("timed out", warnings[0]["message"])
        analysis = _analysis(root)
        self.assertEqual(analysis["inspected"][0]["outcome"], "parse_warning")

    def test_unregistered_release_reject_stays_command_failed(self) -> None:
        root = _collect(
            "S5120-28C-EI",
            "5.20, Release 2210",
            alarm_reply=_read("h3c_s5120ei_standard", "alarm.txt"),
        )
        self.assertFalse(_alarm_row(root)["unsupported"])
        warnings = _alarm_warnings(root)
        self.assertEqual([w["code"] for w in warnings], ["command_failed"], warnings)

    def test_accepted_alarm_on_registered_release_is_parsed(self) -> None:
        root = _collect(
            "S5120-28C-EI",
            "5.20, Release 2202P06",
            alarm_reply="No alarm information.\n",
        )
        row = _alarm_row(root)
        self.assertTrue(row["ok"])
        self.assertFalse(row["unsupported"])
        self.assertEqual(_alarm_warnings(root), [])

    def test_old_meta_without_flag_stays_command_failed(self) -> None:
        root = _collect(
            "S5120-28C-EI",
            "5.20, Release 2202P06",
            alarm_reply=_read("h3c_s5120ei_standard", "alarm.txt"),
        )
        path = root / "data" / _DAY.isoformat() / "sw-1" / "meta_standard.json"
        meta = _meta(root)
        for row in meta["commands"]:
            row.pop("unsupported", None)
        _write_json(path, meta)
        warnings = _alarm_warnings(root)
        self.assertEqual([w["code"] for w in warnings], ["command_failed"], warnings)

    def test_flag_on_a_kept_success_is_ignored(self) -> None:
        root = _collect(
            "S5120-28C-EI",
            "5.20, Release 2202P06",
            alarm_reply=_read("h3c_s5120ei_standard", "alarm.txt"),
        )
        path = root / "data" / _DAY.isoformat() / "sw-1" / "meta_standard.json"
        meta = _meta(root)
        alarm = next(r for r in meta["commands"] if r["name"] == "alarm")
        alarm["ok"] = True
        _write_json(path, meta)
        codes = [w["code"] for w in _alarm_warnings(root)]
        self.assertNotIn("capability_unsupported", codes)


if __name__ == "__main__":
    unittest.main()
