"""P3T9: B9 fail-meta, B10 CLI reject, atomic writes, normalize_ifname hyphens."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.analysis.alarm_text import (  # noqa: E402
    filter_planned_findings,
    normalize_ifname,
    parse_alarm_line,
)
from aion.cli_reject import (  # noqa: E402
    CLI_REJECT_PHRASES,
    PAGING_DISABLE_EXTRA_TOKENS,
    cli_rejected_message,
    paging_disable_rejected,
)
from aion.collect import (  # noqa: E402
    _IDLE_TIMEOUT_RAW_CAP_BYTES,
    CommandResult,
    _cli_rejected_message,
    _run_one_command,
    collect_one,
)
from aion.paths import backups_device_file, command_to_filename  # noqa: E402
from aion.ssh.client import SSHError  # noqa: E402
from aion.profiles.basic import CollectCommand  # noqa: E402
from aion.storage import write_json, write_raw  # noqa: E402


def _inventory(devices: list[dict]) -> Path:
    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, encoding="utf-8"
    )
    json.dump(devices, tmp, ensure_ascii=False)
    tmp.close()
    return Path(tmp.name)


def _huawei_row(device_id: str = "dev-02") -> dict:
    return {
        "id": device_id,
        "hostname": "box",
        "management_ip": "10.0.0.8",
        "vendor": "Huawei",
        "model": "S5720",
        "device_type": "switch",
        "enabled": True,
        "username": "nmclaw",
        "ssh_port": 22,
        "ssh_key": "nmclaw_rsa",
    }


class _FakeClient:
    def __init__(self, **_kwargs: object) -> None:
        pass

    def __enter__(self) -> "_FakeClient":
        return self

    def __exit__(self, *_exc: object) -> None:
        return None

    def run(self, command: str, timeout: float | None = None) -> str:
        return f"# fixture for {command}\nOK\n"


class TestB9FailMeta(unittest.TestCase):
    def setUp(self) -> None:
        self.inv = _inventory([_huawei_row("dev-02")])
        self.addCleanup(lambda: self.inv.unlink(missing_ok=True))
        self.work = Path(tempfile.mkdtemp())
        self.key = self.work / "nmclaw_rsa"
        self.key.write_text("x", encoding="utf-8")
        self.day = date(2026, 8, 21)

    def test_write_raw_oserror_writes_fail_meta_keeps_prior_raw(self) -> None:
        real_write_raw = write_raw
        calls = {"n": 0}

        def flaky(path: Path, content: str) -> Path:
            calls["n"] += 1
            if calls["n"] >= 2:
                raise OSError("disk full")
            return real_write_raw(path, content)

        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=self.key),
            patch("aion.collect.write_raw", side_effect=flaky),
        ):
            result = collect_one(
                "dev-02",
                profile="basic",
                inventory_path=self.inv,
                settings={"ssh": {}},
                day=self.day,
                project_root=self.work,
            )

        self.assertFalse(result.success)
        self.assertEqual(result.exit_hint, 1)
        self.assertIn("OSError", result.message)
        data = self.work / "data" / "2026-08-21" / "dev-02"
        meta_path = data / "meta_basic.json"
        self.assertTrue(meta_path.is_file())
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertFalse(meta["success"])
        self.assertIn("disk full", meta["error"] or "")
        self.assertEqual(meta["ssh_key"], "nmclaw_rsa")
        raw_files = list((self.work / "raw" / "2026-08-21" / "dev-02").glob("*.txt"))
        self.assertGreaterEqual(len(raw_files), 1)
        self.assertTrue(data.is_dir())

    def test_parser_raise_on_standard_writes_fail_meta(self) -> None:
        with (
            patch("aion.collect.SSHClient", _FakeClient),
            patch("aion.collect.resolve_device_ssh_key", return_value=self.key),
            patch(
                "aion.vendors.huawei.parse_huawei_standard",
                side_effect=RuntimeError("parse boom"),
            ),
        ):
            result = collect_one(
                "dev-02",
                profile="standard",
                inventory_path=self.inv,
                settings={"ssh": {}},
                day=self.day,
                project_root=self.work,
            )

        self.assertFalse(result.success)
        self.assertEqual(result.exit_hint, 1)
        meta_path = (
            self.work / "data" / "2026-08-21" / "dev-02" / "meta_standard.json"
        )
        self.assertTrue(meta_path.is_file())
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertFalse(meta["success"])
        self.assertIn("parse boom", meta["error"] or "")
        raw_files = list((self.work / "raw" / "2026-08-21" / "dev-02").glob("*.txt"))
        self.assertGreater(len(raw_files), 0)


class TestB10CliReject(unittest.TestCase):
    def test_invalid_input_marks_command_not_ok(self) -> None:
        body = " ^\nError: Invalid input detected at '^' marker.\n"
        msg = _cli_rejected_message(body)
        self.assertIsNotNone(msg)
        self.assertIn("Invalid input", msg or "")

        class _Client:
            def run(self, command: str, timeout: float | None = None) -> str:
                return body

        work = Path(tempfile.mkdtemp())
        result = _run_one_command(
            _Client(),  # type: ignore[arg-type]
            CollectCommand(name="stack", command="display stack", required=False),
            raw_dir=work,
            config_timeout=30,
            collect_day=date(2026, 8, 21),
            device_id="dev-x",
            root=work,
        )
        self.assertFalse(result.ok)
        self.assertIn("Invalid input", result.error or "")
        self.assertTrue((work / "display_stack.txt").is_file())

    def test_invalid_command_is_reject(self) -> None:
        msg = cli_rejected_message("% Invalid command\n")
        self.assertIsNotNone(msg)
        self.assertIn("Invalid command", msg or "")

    def test_too_many_parameters_is_reject(self) -> None:
        body = " ^\nError:Too many parameters found at '^' position.\n"
        msg = cli_rejected_message(body)
        self.assertEqual(msg, "Error:Too many parameters found at '^' position.")

    def test_shared_phrases_include_invalid_and_existing(self) -> None:
        joined = " ".join(CLI_REJECT_PHRASES)
        self.assertIn("invalid input", joined)
        self.assertIn("invalid command", joined)
        self.assertIn("unrecognized command", joined)

    def test_bare_invalid_is_not_collect_reject(self) -> None:
        self.assertIsNone(cli_rejected_message("Info: something invalid here\n"))

    def test_paging_disable_invalid_is_not_session_kill(self) -> None:
        self.assertIn("invalid", PAGING_DISABLE_EXTRA_TOKENS)
        self.assertTrue(
            paging_disable_rejected(
                "% Error: Invalid input detected at '^' marker.\n"
            )
        )
        self.assertTrue(paging_disable_rejected("Error: Unrecognized command found.\n"))
        # Empty / success output: paging disable accepted, stop trying.
        self.assertFalse(paging_disable_rejected(""))
        self.assertFalse(
            paging_disable_rejected("Info: Current terminal screen-length is 0.\n")
        )


class _ScriptedClient:
    def __init__(self, outcome: str | Exception) -> None:
        self._outcome = outcome

    def run(self, command: str, timeout: float | None = None) -> str:
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


def _run_scripted(
    outcome: str | Exception,
    *,
    work: Path,
    is_config: bool = False,
    command: str = "display current-configuration",
) -> tuple[CommandResult, Path]:
    result = _run_one_command(
        _ScriptedClient(outcome),  # type: ignore[arg-type]
        CollectCommand(
            name="current_configuration",
            command=command,
            required=True,
            is_config=is_config,
        ),
        raw_dir=work,
        config_timeout=30,
        collect_day=date(2026, 9, 22),
        device_id="dev-05",
        root=work,
    )
    raw_path = work / command_to_filename(command)
    return result, raw_path


class TestIdleTimeoutRaw(unittest.TestCase):
    def test_raw_keeps_error_line_and_fragment(self) -> None:
        fragment = "sysname EDGE\n ---- More ----\ninterface GigabitEthernet0/0/1\n"
        exc = SSHError(
            "Command idle-timed out after 300.0s without data "
            "(host=192.0.2.5, buffered=16464 bytes)",
            partial=fragment,
        )
        work = Path(tempfile.mkdtemp())
        result, raw_path = _run_scripted(exc, work=work, is_config=True)
        text = raw_path.read_text(encoding="utf-8")
        self.assertIn("[collect error]", text)
        self.assertIn("idle-timed out", text)
        self.assertIn("sysname EDGE", text)
        self.assertIn("interface GigabitEthernet0/0/1", text)
        self.assertIn("---- More ----", text)
        self.assertFalse(result.ok)
        self.assertEqual(result.bytes, len(fragment.encode("utf-8")))
        backup = backups_device_file("dev-05", date(2026, 9, 22), work)
        self.assertFalse(backup.exists())

    def test_truncation_cap_drops_the_tail(self) -> None:
        head = "HEAD-MARK\n"
        tail = "TAIL-MARK-NOT-KEPT\n"
        filler = "x" * (_IDLE_TIMEOUT_RAW_CAP_BYTES + 100)
        partial = head + filler + tail
        exc = SSHError(
            "Command idle-timed out after 300.0s without data "
            "(host=192.0.2.5, buffered=999999 bytes)",
            partial=partial,
        )
        work = Path(tempfile.mkdtemp())
        result, raw_path = _run_scripted(exc, work=work, is_config=True)
        text = raw_path.read_text(encoding="utf-8")
        self.assertIn("[collect error]", text)
        self.assertIn("HEAD-MARK", text)
        self.assertNotIn("TAIL-MARK-NOT-KEPT", text)
        self.assertIn("[collect truncated]", text)
        self.assertIn(f"cap {_IDLE_TIMEOUT_RAW_CAP_BYTES}", text)
        self.assertLessEqual(result.bytes, _IDLE_TIMEOUT_RAW_CAP_BYTES)
        self.assertGreater(result.bytes, 0)
        kept = text.split("[collect truncated]", 1)[0]
        self.assertLessEqual(len(kept.encode("utf-8")), _IDLE_TIMEOUT_RAW_CAP_BYTES + 1)
        backup = backups_device_file("dev-05", date(2026, 9, 22), work)
        self.assertFalse(backup.exists())

    def test_other_ssh_error_stays_error_line_only(self) -> None:
        exc = SSHError("SSH channel closed unexpectedly on 192.0.2.5")
        work = Path(tempfile.mkdtemp())
        result, raw_path = _run_scripted(exc, work=work, is_config=True)
        text = raw_path.read_text(encoding="utf-8")
        self.assertEqual(text, "[collect error] SSH channel closed unexpectedly on 192.0.2.5\n")
        self.assertEqual(result.bytes, 0)
        self.assertFalse(backups_device_file("dev-05", date(2026, 9, 22), work).exists())

    def test_success_config_still_writes_backup(self) -> None:
        output = "sysname EDGE\ninterface GigabitEthernet0/0/1\n"
        work = Path(tempfile.mkdtemp())
        result, raw_path = _run_scripted(output, work=work, is_config=True)
        self.assertTrue(result.ok)
        self.assertEqual(raw_path.read_text(encoding="utf-8"), output)
        self.assertNotIn("[collect error]", raw_path.read_text(encoding="utf-8"))
        backup = backups_device_file("dev-05", date(2026, 9, 22), work)
        self.assertTrue(backup.is_file())
        self.assertEqual(backup.read_text(encoding="utf-8"), output)

    def test_success_without_is_config_skips_backup(self) -> None:
        output = "cpu 3%\n"
        work = Path(tempfile.mkdtemp())
        result, raw_path = _run_scripted(
            output,
            work=work,
            is_config=False,
            command="display cpu-usage",
        )
        self.assertTrue(result.ok)
        self.assertEqual(raw_path.read_text(encoding="utf-8"), output)
        self.assertFalse(backups_device_file("dev-05", date(2026, 9, 22), work).exists())


class TestAtomicWrite(unittest.TestCase):
    def test_write_json_final_file_complete_no_tmp_left(self) -> None:
        work = Path(tempfile.mkdtemp())
        path = work / "nested" / "foo.json"
        write_json(path, {"a": 1})
        write_json(path, {"a": 2, "b": [1, 2, 3]})
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"a": 2, "b": [1, 2, 3]})
        self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))
        leftovers = list(path.parent.glob("*.tmp"))
        self.assertEqual(leftovers, [])

    def test_write_raw_final_file_complete(self) -> None:
        work = Path(tempfile.mkdtemp())
        path = work / "display_version.txt"
        write_raw(path, "first\n")
        write_raw(path, "second line\n完整\n")
        self.assertEqual(path.read_text(encoding="utf-8"), "second line\n完整\n")
        self.assertEqual(list(path.parent.glob("*.tmp")), [])


class TestNormalizeIfname(unittest.TestCase):
    def test_huawei_gigabitethernet_still_ge(self) -> None:
        self.assertEqual(normalize_ifname("GigabitEthernet0/0/1"), "ge0/0/1")
        self.assertEqual(normalize_ifname('GigabitEthernet4/1/4'), "ge4/1/4")

    def test_h3c_hyphen_aligns_with_plain(self) -> None:
        hyphen = normalize_ifname("Ten-GigabitEthernet1/0/1")
        plain = normalize_ifname("TenGigabitEthernet1/0/1")
        self.assertEqual(hyphen, plain)
        self.assertEqual(hyphen, "te1/0/1")

    def test_shutdown_matches_across_hyphen_forms(self) -> None:
        shutdown = parse_alarm_line(
            "Ten-GigabitEthernet1/0/8 is Administratively DOWN."
        )
        down = parse_alarm_line(
            "TenGigabitEthernet1/0/8 link status is DOWN."
        )
        self.assertIsNotNone(shutdown)
        self.assertIsNotNone(down)
        kept = filter_planned_findings([shutdown, down])  # type: ignore[list-item]
        self.assertEqual(kept, [])


if __name__ == "__main__":
    unittest.main()
