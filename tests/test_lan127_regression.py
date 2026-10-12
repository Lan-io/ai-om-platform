"""LAN-127: production collect CLI accepts only the collector's local today.

The guard lives in ``aion.cli.main`` immediately after argument parsing.
``collect_one`` / ``collect_batch`` still accept a caller-supplied day so
existing temp-root tests keep a deterministic date. This module does not
open SSH and does not write the production data tree.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.cli import build_parser, main as cli_main  # noqa: E402
from aion.collect import BatchResult, CollectResult  # noqa: E402

# Not the wall-clock day. Tests patch ``_local_today``; a real ``date.today()``
# would reject this value and prove the guard ignored the patch.
_TODAY = date(2026, 6, 15)
_PAST = date(2020, 1, 1)
_FUTURE = date(2099, 12, 31)

_ARTIFACT_DIRS = ("raw", "data", "backups")


def _fake_single() -> CollectResult:
    return CollectResult(
        success=True,
        device_id="dev-02",
        exit_hint=0,
        message="OK",
        meta={"commands": [], "raw_dir": "raw/x", "data_dir": "data/x"},
    )


def _fake_batch() -> BatchResult:
    return BatchResult(
        profile="basic",
        success=True,
        exit_hint=0,
        collection_date=_TODAY.isoformat(),
        started_at="2026-06-15 00:00:00",
        finished_at="2026-06-15 00:01:00",
        fail_fast=False,
        outcomes=[],
        summary_path=None,
    )


def _invoke(argv: list[str]) -> tuple[int, str, str]:
    stdout, stderr = StringIO(), StringIO()
    with patch("sys.stdout", stdout), patch("sys.stderr", stderr):
        code = cli_main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


def _snapshot(root: Path) -> tuple[tuple[str, ...], dict[str, bytes]]:
    dirs = tuple(
        sorted(
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_dir()
        )
    )
    files = {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }
    return dirs, files


class _RejectSpies(unittest.TestCase):
    def _rejected(self, argv: list[str]) -> tuple[int, str, str]:
        def _forbid_write(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("collection write during date rejection")

        stdout, stderr = StringIO(), StringIO()
        with (
            patch("sys.stdout", stdout),
            patch("sys.stderr", stderr),
            patch("aion.cli._local_today", return_value=_TODAY),
            patch("aion.cli.collect_one") as collect_one,
            patch("aion.cli.collect_batch") as collect_batch,
            patch("aion.cli.load_settings") as load_settings,
            patch("aion.cli.enforce_license") as enforce_license,
            patch("aion.cli.inventory_path") as inventory_path,
            patch("aion.cli.resolve_data_root") as resolve_data_root,
            patch("aion.collect.load_inventory") as load_inventory,
            patch("aion.collect.SSHClient") as ssh_client,
            patch("aion.ssh.client.SSHClient.connect") as ssh_connect,
            patch("aion.storage.write_raw", side_effect=_forbid_write),
            patch("aion.storage.write_json", side_effect=_forbid_write),
        ):
            code = cli_main(argv)
        self._spies = {
            "collect_one": collect_one,
            "collect_batch": collect_batch,
            "load_settings": load_settings,
            "enforce_license": enforce_license,
            "inventory_path": inventory_path,
            "resolve_data_root": resolve_data_root,
            "load_inventory": load_inventory,
            "ssh_client": ssh_client,
            "ssh_connect": ssh_connect,
        }
        return code, stdout.getvalue(), stderr.getvalue()

    def _assert_rejected(self, argv: list[str], requested: date, when: str) -> None:
        code, out, err = self._rejected(argv)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(f"--date {requested.isoformat()} is {when} ", err)
        self.assertIn(f"local today ({_TODAY.isoformat()})", err)
        self.assertIn("Omit --date", err)
        self.assertIn("generate_daily_report.py", err)
        self.assertIn("Do not collect devices into a past or future directory", err)
        for spy in self._spies.values():
            spy.assert_not_called()


class TestPastAndFutureRejected(_RejectSpies):
    def test_past_device_id_exits_2_before_side_effects(self) -> None:
        self._assert_rejected(
            ["--profile", "basic", "--device-id", "dev-02", "--date", _PAST.isoformat()],
            _PAST,
            "before",
        )

    def test_past_all_exits_2_before_side_effects(self) -> None:
        self._assert_rejected(
            ["--profile", "basic", "--all", "--date", _PAST.isoformat()],
            _PAST,
            "before",
        )

    def test_future_device_id_exits_2_before_side_effects(self) -> None:
        self._assert_rejected(
            [
                "--profile",
                "basic",
                "--device-id",
                "dev-02",
                "--date",
                _FUTURE.isoformat(),
            ],
            _FUTURE,
            "after",
        )

    def test_future_all_exits_2_before_side_effects(self) -> None:
        self._assert_rejected(
            ["--profile", "standard", "--all", "--date", _FUTURE.isoformat()],
            _FUTURE,
            "after",
        )

    def test_env_var_does_not_bypass_past_date(self) -> None:
        with patch.dict(
            os.environ,
            {"AION_FORCE_DATE": "1", "AION_ALLOW_HISTORICAL_COLLECT": "1"},
        ):
            self._assert_rejected(
                [
                    "--profile",
                    "basic",
                    "--device-id",
                    "dev-02",
                    "--date",
                    _PAST.isoformat(),
                ],
                _PAST,
                "before",
            )


class TestTodayAndOmittedAllowed(unittest.TestCase):
    def _allow(
        self,
        argv: list[str],
        *,
        single: bool,
    ) -> MagicMock:
        target = "aion.cli.collect_one" if single else "aion.cli.collect_batch"
        fake = _fake_single() if single else _fake_batch()
        with (
            patch("aion.cli._local_today", return_value=_TODAY),
            patch("aion.cli.load_settings", return_value={"ssh": {}}) as load_settings,
            patch("aion.cli.enforce_license") as enforce_license,
            patch("aion.cli.inventory_path", return_value=Path("inventory.json")),
            patch(target, return_value=fake) as collect,
            patch("aion.ssh.client.SSHClient.connect") as ssh_connect,
        ):
            code, out, err = _invoke(argv)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        if single:
            self.assertIn("[ok]", out)
        else:
            self.assertIn("[summary] result=OK", out)
        load_settings.assert_called_once()
        enforce_license.assert_called_once()
        collect.assert_called_once()
        ssh_connect.assert_not_called()
        return collect

    def test_explicit_today_device_id_passes_date_guard(self) -> None:
        collect = self._allow(
            [
                "--profile",
                "basic",
                "--device-id",
                "dev-02",
                "--date",
                _TODAY.isoformat(),
            ],
            single=True,
        )
        self.assertEqual(collect.call_args.kwargs["day"], _TODAY)

    def test_explicit_today_all_passes_date_guard(self) -> None:
        collect = self._allow(
            ["--profile", "basic", "--all", "--date", _TODAY.isoformat()],
            single=False,
        )
        self.assertEqual(collect.call_args.kwargs["day"], _TODAY)

    def test_omitted_date_device_id_keeps_default(self) -> None:
        collect = self._allow(
            ["--profile", "basic", "--device-id", "dev-02"],
            single=True,
        )
        self.assertIsNone(collect.call_args.kwargs["day"])

    def test_omitted_date_all_keeps_default(self) -> None:
        collect = self._allow(
            ["--profile", "basic", "--all"],
            single=False,
        )
        self.assertIsNone(collect.call_args.kwargs["day"])
        self.assertFalse(collect.call_args.kwargs["fail_fast"])


class TestLocalTodayNotUtc(unittest.TestCase):
    def test_utc_previous_day_does_not_replace_local_today(self) -> None:
        """Local today is allowed even when UTC is still the previous day."""
        local_today = date(2026, 6, 15)
        utc_day = date(2026, 6, 14)

        def _now(*_args: object, **_kwargs: object) -> datetime:
            return datetime(2026, 6, 14, 16, 30)

        with (
            patch("aion.cli._local_today", return_value=local_today),
            patch("aion.cli.datetime") as clock,
            patch("aion.cli.load_settings", return_value={"ssh": {}}),
            patch("aion.cli.enforce_license"),
            patch("aion.cli.inventory_path", return_value=Path("inventory.json")),
            patch("aion.cli.collect_one", return_value=_fake_single()) as collect_one,
            patch("aion.cli.collect_batch") as collect_batch,
            patch("aion.ssh.client.SSHClient.connect") as ssh_connect,
        ):
            clock.strptime.side_effect = datetime.strptime
            clock.now.side_effect = _now
            clock.utcnow.side_effect = _now
            code, _out, err = _invoke(
                [
                    "--profile",
                    "basic",
                    "--device-id",
                    "dev-02",
                    "--date",
                    local_today.isoformat(),
                ]
            )
            self.assertEqual(code, 0, err)
            self.assertEqual(collect_one.call_args.kwargs["day"], local_today)
            collect_batch.assert_not_called()
            ssh_connect.assert_not_called()

            collect_one.reset_mock()
            code, out, err = _invoke(
                [
                    "--profile",
                    "basic",
                    "--device-id",
                    "dev-02",
                    "--date",
                    utc_day.isoformat(),
                ]
            )
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(f"--date {utc_day.isoformat()} is before ", err)
        self.assertIn(f"local today ({local_today.isoformat()})", err)
        collect_one.assert_not_called()
        collect_batch.assert_not_called()
        ssh_connect.assert_not_called()


class TestNoFilesystemSideEffects(unittest.TestCase):
    def _seed(self, root: Path) -> None:
        samples = {
            "raw/2020-01-01/dev-02/display_version.txt": b"old-raw\n",
            "data/2020-01-01/dev-02/meta_basic.json": b'{"success": true}\n',
            "data/2020-01-01/summary_basic.json": b'{"profile": "basic"}\n',
            "data/2020-01-01/summary.json": b'{"profile": "basic"}\n',
            "backups/2020-01-01/dev-02.cfg": b"old-config\n",
        }
        for rel, payload in samples.items():
            path = root.joinpath(*rel.split("/"))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
        inventory = root / "inventory.json"
        inventory.write_text("[]\n", encoding="utf-8")
        data_root = root.as_posix().replace("'", "''")
        (root / "settings.yaml").write_text(
            f"paths:\n  data_root: '{data_root}'\n",
            encoding="utf-8",
        )

    def test_reject_does_not_create_or_rewrite_artifacts(self) -> None:
        cases = (
            ("past-device", _PAST, ["--device-id", "dev-02"]),
            ("past-all", _PAST, ["--all"]),
            ("future-device", _FUTURE, ["--device-id", "dev-02"]),
            ("future-all", _FUTURE, ["--all"]),
        )
        for name, requested, target in cases:
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    self._seed(root)
                    before = _snapshot(root)
                    env = {"AION_DATA_ROOT": str(root), "AION_FORCE_DATE": "1"}
                    argv = [
                        "--profile",
                        "basic",
                        *target,
                        "--date",
                        requested.isoformat(),
                        "--config",
                        str(root / "settings.yaml"),
                        "--inventory",
                        str(root / "inventory.json"),
                    ]
                    with patch.dict(os.environ, env):
                        code, out, err = _invoke_rejected(argv)
                    self.assertEqual(code, 2, err)
                    self.assertEqual(out, "")
                    self.assertIn(requested.isoformat(), err)
                    self.assertEqual(_snapshot(root), before)
                    for artifact in _ARTIFACT_DIRS:
                        self.assertTrue((root / artifact).is_dir(), artifact)


def _invoke_rejected(argv: list[str]) -> tuple[int, str, str]:
    """Run a reject path with spies so a broken guard cannot open SSH."""

    def _forbid_write(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("collection write during date rejection")

    stdout, stderr = StringIO(), StringIO()
    with (
        patch("sys.stdout", stdout),
        patch("sys.stderr", stderr),
        patch("aion.cli._local_today", return_value=_TODAY),
        patch("aion.cli.collect_one") as collect_one,
        patch("aion.cli.collect_batch") as collect_batch,
        patch("aion.cli.load_settings") as load_settings,
        patch("aion.cli.enforce_license") as enforce_license,
        patch("aion.cli.inventory_path") as inventory_path,
        patch("aion.cli.resolve_data_root") as resolve_data_root,
        patch("aion.collect.load_inventory") as load_inventory,
        patch("aion.collect.SSHClient") as ssh_client,
        patch("aion.ssh.client.SSHClient.connect") as ssh_connect,
        patch("aion.storage.write_raw", side_effect=_forbid_write),
        patch("aion.storage.write_json", side_effect=_forbid_write),
    ):
        code = cli_main(argv)
    for spy in (
        collect_one,
        collect_batch,
        load_settings,
        enforce_license,
        inventory_path,
        resolve_data_root,
        load_inventory,
        ssh_client,
        ssh_connect,
    ):
        spy.assert_not_called()
    return code, stdout.getvalue(), stderr.getvalue()


class TestArgumentSurface(unittest.TestCase):
    def test_invalid_date_stays_argparse_usage_error(self) -> None:
        with (
            patch("sys.stderr", StringIO()),
            patch("aion.cli.collect_one") as collect_one,
            patch("aion.cli.collect_batch") as collect_batch,
            patch("aion.cli.load_settings") as load_settings,
            patch("aion.ssh.client.SSHClient.connect") as ssh_connect,
        ):
            with self.assertRaises(SystemExit) as ctx:
                cli_main(
                    [
                        "--profile",
                        "basic",
                        "--device-id",
                        "dev-02",
                        "--date",
                        "2026/10/12",
                    ]
                )
        self.assertEqual(ctx.exception.code, 2)
        collect_one.assert_not_called()
        collect_batch.assert_not_called()
        load_settings.assert_not_called()
        ssh_connect.assert_not_called()

    def test_help_states_local_today_only_and_has_no_force_date(self) -> None:
        help_text = build_parser().format_help()
        self.assertIn("local today", help_text)
        self.assertIn("generate_daily_report.py", help_text)
        self.assertNotIn("force-date", help_text)
        self.assertNotIn("force_date", help_text)
        with patch("sys.stderr", StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                build_parser().parse_args(
                    ["--profile", "basic", "--device-id", "dev-02", "--force-date"]
                )
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
