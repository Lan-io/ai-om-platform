"""Regression tests for the 2026-11-20 read-only security review fixes."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from aion.analysis import analyze_day, load_day  # noqa: E402
from aion.analysis.backup_continuity import (  # noqa: E402
    SENSITIVE_SNIPPET_PLACEHOLDER,
    normalize_backup_text,
    redact_change_summary,
    short_change_summary,
)
from aion.cockpit.read_model import assemble_day  # noqa: E402
from aion.collect import _ssh_client_kwargs  # pyright: ignore[reportPrivateUsage]  # noqa: E402
from aion.demo.sanitize import build_plan, sanitize_text  # noqa: E402
from aion.inventory import InventoryError, resolve_legacy_algorithms  # noqa: E402
from aion.registration import assemble_rows  # noqa: E402
from aion.report.renderer import bar_svg, render_html  # noqa: E402

DAY = date(2026, 4, 2)
PREV = date(2026, 3, 28)

# Plaintext secrets that must never leave the backup file.
_SECRETS = ("PubComm42", "S1mpleP@ss", "Pl41nPass", "Psk-Secret9", "KeyStr0ng")

_PREV_CFG = """\
sysname CORE-1
snmp-agent community read OldComm01
local-user admin password simple OldP@ss
interface GigabitEthernet0/0/1
 description uplink
"""

_TODAY_CFG = """\
sysname CORE-1
snmp-agent community read PubComm42
local-user admin password simple S1mpleP@ss
interface GigabitEthernet0/0/1
 description uplink
"""


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _layout(root: Path, prev_cfg: str, today_cfg: str) -> dict:
    _write_json(
        root / "docs" / "device-inventory.json",
        [
            {
                "id": "dev-core",
                "hostname": "CORE-1",
                "management_ip": "192.0.2.10",
                "vendor": "Huawei",
                "role": "core",
                "device_type": "switch",
                "enabled": True,
                "tags": [],
            }
        ],
    )
    day_dir = root / "data" / DAY.isoformat()
    _write_json(day_dir / "dev-core" / "identity.json", {"hostname": "CORE-1"})
    _write_json(day_dir / "dev-core" / "meta_basic.json", {"success": True})
    for day, text in ((PREV, prev_cfg), (DAY, today_cfg)):
        path = root / "backups" / day.isoformat() / "dev-core.cfg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    analysis = analyze_day(load_day(DAY, root=root))
    _write_json(root / "reports" / DAY.isoformat() / "analysis.json", analysis)
    return analysis


class TestBackupSnippetRedaction(unittest.TestCase):
    def _assert_clean(self, text: str) -> None:
        for secret in _SECRETS:
            self.assertNotIn(secret, text)

    def test_sensitive_lines_are_hidden_but_counts_stay(self) -> None:
        cases = {
            "snmp-agent community read PubComm42": "community",
            "local-user admin password simple S1mpleP@ss": "simple",
            "super password level 3 Pl41nPass": "password",
            " pre-shared-key Psk-Secret9": "pre-shared",
            " authentication-mode md5 key KeyStr0ng": "key",
            "radius-server shared-key cipher secret Psk-Secret9": "secret",
        }
        for line in cases:
            with self.subTest(line=line):
                summary = short_change_summary("sysname A\n", f"sysname A\n{line}\n", PREV)
                self.assertIn("+1/-0", summary)
                self.assertIn(SENSITIVE_SNIPPET_PLACEHOLDER, summary)
                self._assert_clean(summary)

    def test_plain_lines_still_show(self) -> None:
        summary = short_change_summary("sysname A\n", "sysname A\nntp server 192.0.2.1\n", PREV)
        self.assertIn("ntp server 192.0.2.1", summary)

    def test_changed_community_still_counts_as_change(self) -> None:
        # Equality is not relaxed: a new community string is a real change.
        self.assertNotEqual(normalize_backup_text(_PREV_CFG), normalize_backup_text(_TODAY_CFG))
        with tempfile.TemporaryDirectory() as tmp:
            analysis = _layout(Path(tmp), _PREV_CFG, _TODAY_CFG)
        row = analysis["inspected"][0]
        self.assertEqual(row["backup_status"], "changed")
        self.assertIn("+2/-2", row["backup_change_summary"])
        self.assertIn(SENSITIVE_SNIPPET_PLACEHOLDER, row["backup_change_summary"])
        self._assert_clean(json.dumps(analysis, ensure_ascii=False))

    def test_report_registration_and_cockpit_have_no_plaintext(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            analysis = _layout(root, _PREV_CFG, _TODAY_CFG)
            html = render_html(analysis)
            self.assertIn(SENSITIVE_SNIPPET_PLACEHOLDER, html)
            self._assert_clean(html)

            rows = assemble_rows(root / "docs" / "device-inventory.json", day=DAY, root=root)
            backup = rows[0].backup
            self.assertTrue(backup.startswith("有变更"))
            self._assert_clean(backup)

            summary = assemble_day(root, DAY, program_root=root, load_details=True)
            payload = json.dumps(summary.to_dict(), ensure_ascii=False)
            self.assertIn(SENSITIVE_SNIPPET_PLACEHOLDER, payload)
            self._assert_clean(payload)

    def test_existing_ciphertext_masking_is_unchanged(self) -> None:
        prev = "snmp-agent community %@%@abcWed$1$OLDTOKEN ro\ninterface x\n"
        today = "snmp-agent community %@%@zzzThu$8$NEWTOKEN ro\ninterface x\n"
        self.assertEqual(normalize_backup_text(prev), normalize_backup_text(today))


class TestFirstChangeSnippet(unittest.TestCase):
    def test_later_replace_block_does_not_overwrite_first(self) -> None:
        prev = "a\nntp server 192.0.2.1\nb\nc\nd\nclock timezone X\ne\n"
        curr = "a\nntp server 192.0.2.9\nb\nc\nd\nclock timezone Y\ne\n"
        summary = short_change_summary(prev, curr, PREV)
        self.assertIn("+2/-2", summary)
        self.assertIn("ntp server 192.0.2.9", summary)
        self.assertNotIn("clock timezone", summary)

    def test_insert_before_replace_keeps_insert(self) -> None:
        prev = "a\nb\nc\nd\nold line\n"
        curr = "a\nnew first\nb\nc\nd\nnew line\n"
        summary = short_change_summary(prev, curr, PREV)
        self.assertIn("new first", summary)
        self.assertNotIn("new line", summary)


class TestDemoSummaryRedaction(unittest.TestCase):
    def test_stored_summary_snippet_is_redacted(self) -> None:
        old = "较 2026-08-19：+1/-1 行；snmp-agent community read PubComm42"
        self.assertEqual(
            redact_change_summary(old),
            f"较 2026-08-19：+1/-1 行；{SENSITIVE_SNIPPET_PLACEHOLDER}",
        )
        plan = build_plan([], b"0123456789abcdef")
        out = sanitize_text(f'<span class="sid">{old}</span>', plan)
        self.assertNotIn("PubComm42", out)
        self.assertIn(f"{SENSITIVE_SNIPPET_PLACEHOLDER}</span>", out)

    def test_plain_summary_is_kept(self) -> None:
        text = "较 2026-08-19：+2/-1 行；hostname foo"
        self.assertEqual(redact_change_summary(text), text)


class TestBarSvgEscape(unittest.TestCase):
    def test_label_is_escaped(self) -> None:
        svg = bar_svg([{"key": "P0", "label": "<script>x</script>&", "value": 1}])
        self.assertNotIn("<script>", svg)
        self.assertIn("&lt;script&gt;x&lt;/script&gt;&amp;", svg)


class TestPerDeviceLegacyAlgorithms(unittest.TestCase):
    _BASE = {
        "id": "dev-1",
        "management_ip": "192.0.2.1",
        "username": "ro",
        "ssh_port": 22,
    }

    def _kwargs(self, device: dict, ssh_cfg: dict) -> dict:
        return _ssh_client_kwargs(device, ssh_cfg, Path("/nonexistent/key"), {})

    def test_absent_field_uses_global(self) -> None:
        self.assertIs(self._kwargs(dict(self._BASE), {})["allow_legacy_algorithms"], True)
        self.assertIs(
            self._kwargs(dict(self._BASE), {"allow_legacy_algorithms": False})[
                "allow_legacy_algorithms"
            ],
            False,
        )

    def test_device_field_overrides_global(self) -> None:
        off = dict(self._BASE, legacy_algorithms=False)
        on = dict(self._BASE, legacy_algorithms=True)
        self.assertIs(
            self._kwargs(off, {"allow_legacy_algorithms": True})["allow_legacy_algorithms"],
            False,
        )
        self.assertIs(
            self._kwargs(on, {"allow_legacy_algorithms": False})["allow_legacy_algorithms"],
            True,
        )

    def test_null_means_global(self) -> None:
        self.assertIs(resolve_legacy_algorithms({"legacy_algorithms": None}, False), False)

    def test_non_bool_is_rejected(self) -> None:
        for bad in ("false", 0, 1, "yes"):
            with self.subTest(bad=bad), self.assertRaises(InventoryError):
                resolve_legacy_algorithms({"id": "dev-1", "legacy_algorithms": bad}, True)


if __name__ == "__main__":
    unittest.main()
