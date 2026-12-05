"""LAN-173: saved command text keeps column spacing.

``_clean_output`` no longer turns a run of 8+ spaces or tabs into one space.
Vendor parsers already accept wide columns (``\\s+`` or ``str.split``). This
module checks both sides: the cleaner keeps a wide row, and widening the
column gaps in the shipped fixtures does not change a parse. H3C basic has
no fixture directory; the H3C standard fixtures cover that vendor.

A column gap is an isolated single space with a non-letter on at least one
side (``GE1/0/1 up``, ``is: 0``). Letter-to-letter spaces stay, because those
are prose (``uptime is``, ``Unrecognized command``), not a restored column.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

import aion.parsers._common as _common  # noqa: E402
from aion.parsers.dptech_basic import parse_dptech_basic  # noqa: E402
from aion.parsers.huawei_basic import parse_huawei_basic  # noqa: E402
from aion.ssh.client import SSHClient  # noqa: E402
from aion.vendors import get_plugin  # noqa: E402
from test_dptech_basic_switch import _load_raw as load_dptech_basic  # noqa: E402
from test_huawei_basic_firewall import _load_raw as load_huawei_basic  # noqa: E402
from test_huawei_wlc import _load_raw as load_wlc_basic  # noqa: E402
from test_lan154_regression import _CASES, _FrozenDateTime  # noqa: E402

_FIXTURES = Path(__file__).resolve().parent / "fixtures"
_WIDE = " " * 10


def _widen_column_gaps(text: str) -> str:
    """Expand isolated column gaps to 10 spaces. Prose spaces stay."""

    def repl(match: re.Match[str]) -> str:
        left, right = match.group(1), match.group(2)
        if left[-1].isalpha() and right[0].isalpha():
            return match.group(0)
        return left + _WIDE + right

    return re.sub(r"(?<![ \t])(\S) (\S)(?![ \t])", repl, text)


def _norm(value: object) -> object:
    if isinstance(value, str):
        return re.sub(r"[ \t]+", " ", value).strip()
    if isinstance(value, dict):
        return {key: _norm(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_norm(item) for item in value]
    return value


def _widen_raw(raw: dict[str, str]) -> dict[str, str]:
    return {key: _widen_column_gaps(value) for key, value in raw.items()}


class TestCleanOutputKeepsColumns(unittest.TestCase):
    def _client(self) -> SSHClient:
        return SSHClient(
            "192.0.2.1",
            "nmclaw",
            private_key_path=None,
            max_retries=1,
            command_timeout=3.0,
            retry_interval=0.01,
            max_more_pages=4,
        )

    def test_wide_table_row_is_not_collapsed(self) -> None:
        row = "GE1/0/1" + _WIDE + "up" + (" " * 12) + "up" + ("\t" * 8) + "0"
        raw = row + "   \n<LAB-SW>\n"
        cleaned = self._client()._clean_output(raw, "display interface brief")
        self.assertEqual(cleaned, row + "\n")
        self.assertNotIn("GE1/0/1 up", cleaned)

    def test_trailing_whitespace_is_stripped_per_line(self) -> None:
        raw = "banner  hello    \n<LAB-SW>\n"
        cleaned = self._client()._clean_output(raw, "display current-configuration")
        self.assertEqual(cleaned, "banner  hello\n")


class TestWidenedFixturesStillParse(unittest.TestCase):
    def test_standard_column_gaps_do_not_change_the_parse(self) -> None:
        original = _common.datetime
        _common.datetime = _FrozenDateTime
        try:
            for folder_name, vendor, model, _device_type, software, loader in _CASES:
                with self.subTest(folder=folder_name):
                    raw = loader(_FIXTURES / folder_name)
                    plugin = get_plugin(vendor)
                    self.assertIsNotNone(plugin)
                    assert plugin is not None
                    base = plugin.parse(
                        "standard", raw, model=model, software=software
                    )
                    wide = plugin.parse(
                        "standard",
                        _widen_raw(raw),
                        model=model,
                        software=software,
                    )
                    self.assertNotEqual(raw, _widen_raw(raw))
                    self.assertEqual(_norm(base), _norm(wide))
        finally:
            _common.datetime = original

    def test_basic_column_gaps_do_not_change_the_parse(self) -> None:
        cases: tuple[tuple[str, Any, dict[str, str]], ...] = (
            (
                "huawei_s12700e",
                parse_huawei_basic,
                load_huawei_basic(_FIXTURES / "huawei_s12700e"),
            ),
            (
                "huawei_usg9560",
                parse_huawei_basic,
                load_huawei_basic(_FIXTURES / "huawei_usg9560"),
            ),
            (
                "huawei_ac6005",
                parse_huawei_basic,
                load_wlc_basic(_FIXTURES / "huawei_ac6005"),
            ),
            (
                "huawei_s5720",
                parse_huawei_basic,
                load_huawei_basic(_FIXTURES / "huawei_s5720"),
            ),
            (
                "dptech_adx3000",
                parse_dptech_basic,
                load_dptech_basic(_FIXTURES / "dptech_adx3000"),
            ),
            (
                "dptech_lsw6600",
                parse_dptech_basic,
                load_dptech_basic(_FIXTURES / "dptech_lsw6600"),
            ),
        )
        for name, parser, raw in cases:
            with self.subTest(folder=name):
                widened = _widen_raw(raw)
                self.assertNotEqual(raw, widened)
                self.assertEqual(_norm(parser(raw)), _norm(parser(widened)))

    def test_widen_leaves_prose_and_expands_a_column(self) -> None:
        prose = "uptime is 3 weeks"
        column = "GE1/0/1 up"
        self.assertEqual(_widen_column_gaps(prose), prose)
        self.assertEqual(_widen_column_gaps(column), "GE1/0/1" + _WIDE + "up")
