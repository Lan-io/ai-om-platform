"""Read-only command guard (AGENTS.md Hard Rules: read-only account, no writes).

The device account is read-only, but that is the device's guard, not ours.
This test is the code-side guard: every command the collectors can send must
be one read-only line.

Covered sources:

- every ``basic`` / ``standard`` table any registered vendor plugin returns,
  for each device type in the inventory plus ``None``;
- every registered series command (``profiles/capabilities``);
- the session-local paging commands the SSH client sends after login;
- the ``PROBES`` tables (candidates and extras) of ``scripts/probe_*.py``.

Allowed:

- a single line whose first word is the vendor's read verb
  (``_READ_VERB``: Huawei / H3C ``display``, DPtech ``show``), with no
  pipe, redirect, or command separator;
- exactly the session-local paging commands in ``_PAGING_COMMANDS``. They
  change the current session only and are never saved.

A new vendor, verb, or paging command fails here until this file is updated
on purpose. Do not widen the rule to make a table pass.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from types import ModuleType
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.profiles.capabilities import series_profiles  # noqa: E402
from aion.ssh import client as ssh_client  # noqa: E402
from aion.vendors import REGISTRY  # noqa: E402

# Inventory vendor -> the only verb a collection command may start with.
_READ_VERB: dict[str, str] = {
    "Huawei": "display",
    "H3C": "display",
    "DPtech": "show",
}

# Session-local paging disable. Huawei: ``screen-length 0 temporary``;
# H3C Comware: ``screen-length disable`` (user view, current session only).
_PAGING_COMMANDS = frozenset({"screen-length 0 temporary", "screen-length disable"})

# Characters that could chain, pipe, or redirect output on a device CLI.
_FORBIDDEN_CHARS = ("\n", "\r", ";", "|", ">", "<", "&")

_PROFILES = ("basic", "standard", "deep")
_BASE_DEVICE_TYPES: tuple[str | None, ...] = (
    None,
    "switch",
    "firewall",
    "loadbalancer",
    "wlc",
)


def readonly_violation(vendor: str, command: str) -> str | None:
    """Return why ``command`` is not allowed for ``vendor``, or None."""
    verb = _READ_VERB.get(vendor)
    if verb is None:
        return f"no read verb registered for vendor {vendor!r}"
    for ch in _FORBIDDEN_CHARS:
        if ch in command:
            return f"forbidden character {ch!r}"
    if command != command.strip() or "  " in command:
        return "leading, trailing or double spaces"
    words = command.split(" ")
    if words[0] != verb:
        return f"must start with {verb!r}"
    if len(words) < 2:
        return f"bare {verb!r} with no target"
    return None


def _inventory_device_types() -> set[str]:
    data: Any = json.loads(
        (_ROOT / "docs" / "device-inventory.json").read_text(encoding="utf-8")
    )
    devices = data["devices"] if isinstance(data, dict) else data
    return {str(d["device_type"]) for d in devices if d.get("device_type")}


def _plugin_commands() -> list[tuple[str, str, str]]:
    """(vendor, origin, command) for every table a registered plugin returns."""
    types: list[str | None] = list(_BASE_DEVICE_TYPES)
    types.extend(sorted(_inventory_device_types() - {t for t in types if t}))
    out: list[tuple[str, str, str]] = []
    for plugin in REGISTRY.all_plugins():
        for profile in _PROFILES:
            for dtype in types:
                if not plugin.supports(profile, dtype):
                    continue
                for cmd in plugin.commands(profile, dtype):
                    origin = f"{profile}/{dtype}/{cmd.name}"
                    out.append((plugin.vendor, origin, cmd.command))
    return out


def _series_commands() -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for profile in series_profiles():
        for cmd in profile.commands:
            origin = f"series/{'/'.join(profile.series)}/{cmd.name}"
            out.append((profile.vendor, origin, cmd.command))
    return out


_PROBE_VENDORS: dict[str, str] = {
    "probe_huawei_standard.py": "Huawei",
    "probe_h3c_standard.py": "H3C",
    "probe_dptech_standard.py": "DPtech",
    "probe_dptech_adx_standard.py": "DPtech",
}


def _load_script(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"_probe_{path.stem}", str(path))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Probe scripts define dataclasses, which look their module up here.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _probe_commands() -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for name, vendor in _PROBE_VENDORS.items():
        module = _load_script(_ROOT / "scripts" / name)
        probes: list[dict[str, Any]] = module.PROBES
        for spec in probes:
            origin = f"{name}/{spec['name']}"
            for cmd in spec.get("candidates") or []:
                out.append((vendor, origin, str(cmd)))
            for extra in spec.get("extras") or []:
                cmd = extra if isinstance(extra, str) else extra["command"]
                out.append((vendor, f"{origin}/extra", str(cmd)))
    return out


class TestReadonlyCommandWhitelist(unittest.TestCase):
    def _assert_all_readonly(self, rows: list[tuple[str, str, str]]) -> None:
        bad = [
            f"{vendor} {origin}: {command!r} ({why})"
            for vendor, origin, command in rows
            if (why := readonly_violation(vendor, command)) is not None
        ]
        self.assertEqual(bad, [], "non-read-only commands:\n" + "\n".join(bad))

    def test_every_registered_vendor_has_a_read_verb(self) -> None:
        missing = [v for v in REGISTRY.names() if v not in _READ_VERB]
        self.assertEqual(missing, [], "add the vendor's read verb to _READ_VERB on purpose")

    def test_plugin_tables_are_readonly(self) -> None:
        rows = _plugin_commands()
        vendors = {vendor for vendor, _, _ in rows}
        self.assertEqual(vendors, set(REGISTRY.names()))
        self._assert_all_readonly(rows)

    def test_series_commands_are_readonly(self) -> None:
        self._assert_all_readonly(_series_commands())

    def test_probe_tables_are_readonly(self) -> None:
        found = sorted(p.name for p in (_ROOT / "scripts").glob("probe_*.py"))
        self.assertEqual(found, sorted(_PROBE_VENDORS), "register new probe scripts here")
        rows = _probe_commands()
        self.assertTrue(rows)
        self._assert_all_readonly(rows)

    def test_paging_commands_are_exactly_the_session_local_ones(self) -> None:
        sent = getattr(ssh_client, "_DISABLE_PAGING_COMMANDS")
        self.assertEqual(frozenset(sent), _PAGING_COMMANDS)
        self.assertEqual(len(sent), len(_PAGING_COMMANDS))


class TestReadonlyViolationRejects(unittest.TestCase):
    """The checker itself must reject write and chained commands."""

    def test_rejects_write_and_mode_commands(self) -> None:
        for vendor, command in (
            ("Huawei", "save"),
            ("Huawei", "system-view"),
            ("Huawei", "undo info-center enable"),
            ("H3C", "reset counters interface"),
            ("H3C", "reboot"),
            ("DPtech", "configure"),
            ("DPtech", "display version"),
            ("Huawei", "show version"),
            ("Huawei", "dis version"),
            ("Huawei", "display"),
            ("Huawei", " display version"),
        ):
            with self.subTest(vendor=vendor, command=command):
                self.assertIsNotNone(readonly_violation(vendor, command))

    def test_rejects_chaining_and_redirects(self) -> None:
        for command in (
            "display version\nsave",
            "display version\rsave",
            "display version; save",
            "display current-configuration | redirect flash:/x.cfg",
            "display current-configuration > flash:/x.cfg",
        ):
            with self.subTest(command=command):
                self.assertIsNotNone(readonly_violation("Huawei", command))

    def test_rejects_unknown_vendor(self) -> None:
        self.assertIsNotNone(readonly_violation("Cisco", "show version"))

    def test_accepts_plain_read_commands(self) -> None:
        self.assertIsNone(readonly_violation("Huawei", "display logbuffer size 50"))
        self.assertIsNone(readonly_violation("DPtech", "show logging syslog recent 50"))


if __name__ == "__main__":
    unittest.main()
