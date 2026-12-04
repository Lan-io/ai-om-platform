"""LAN-130 recovery coordinator. Temp roots, fake runners, no SSH, no --all.

The wrapper lock test copies the real scripts into a temp repo. It does not
execute ``scripts/run_*.ps1`` from this source tree.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.recovery.coordinator import (  # noqa: E402
    EXIT_CLOSED,
    EXIT_LOCK,
    EXIT_OK,
    DEFAULT_MAX_CHECKS,
    Clock,
    RecoveryEnv,
    run_check,
    run_watch,
)
from aion.recovery.lock import (  # noqa: E402
    ExclusiveFileLock,
    LockReentryError,
    coordinator_lock_path,
    pipeline_lock_path,
)
from aion.recovery.probe import evaluate, load_rules, tcp_probe  # noqa: E402
from aion.recovery.run import (  # noqa: E402
    CommandRejected,
    assert_allowed,
    run_commands,
    stage_commands,
)
from aion.recovery.state import classify_stage, parse_wrapper_log, stage_log_path  # noqa: E402

_DAY = "2026-10-16"
_PAST = "2026-10-15"
_PY = Path(sys.executable)


class FakeClock(Clock):
    def __init__(self, moment: datetime) -> None:
        self.moment = moment
        self.slept: list[float] = []
        self.on_sleep: Callable[[FakeClock], None] | None = None

    def now(self) -> datetime:
        return self.moment

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.moment = self.moment + timedelta(seconds=seconds)
        if self.on_sleep is not None:
            self.on_sleep(self)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M:%S")


def _devices(count: int, failed: int) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for index in range(1, count + 1):
        status = "fail" if index <= failed else "ok"
        rows.append(
            {
                "device_id": f"dev-{index:02d}",
                "hostname": f"host-{index}",
                "vendor": "huawei",
                "management_ip": "192.0.2.10",
                "status": status,
                "message": "",
            }
        )
    return rows


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _touch(path: Path, moment: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("x", encoding="utf-8")
    epoch = moment.timestamp()
    os.utime(path, (epoch, epoch))


def _summary(
    root: Path,
    profile: str,
    *,
    moment: datetime,
    eligible: int = 22,
    failed: int = 0,
    day: str = _DAY,
) -> None:
    succeeded = eligible - failed
    started = moment - timedelta(minutes=9)
    payload = {
        "profile": profile,
        "mode": "all",
        "collection_date": day,
        "started_at": _stamp(started),
        "finished_at": _stamp(moment),
        "fail_fast": False,
        "eligible_count": eligible,
        "attempted_count": eligible,
        "succeeded_count": succeeded,
        "failed_count": failed,
        "skipped_count": 0,
        "not_attempted_count": 0,
        "success": failed == 0,
        "devices": _devices(eligible, failed),
    }
    _write_json(root / "data" / day / f"summary_{profile}.json", payload)


def _log(
    root: Path,
    stage: str,
    *,
    start: datetime,
    end: datetime,
    code: int,
    day: str = _DAY,
    extra_start: datetime | None = None,
    open_start: bool = False,
) -> None:
    lines = [f"[{_stamp(start)}] start python=py cwd=repo profile={stage}"]
    if not open_start:
        lines.append(f"[{_stamp(end)}] exit={code}")
    if extra_start is not None:
        lines.append(f"[{_stamp(extra_start)}] start python=py cwd=repo again")
        lines.append(f"[{_stamp(extra_start)}] exit={code}")
    path = stage_log_path(root, stage, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _report_files(root: Path, generated: datetime, basic_done: datetime, standard_done: datetime) -> None:
    payload = {
        "date": _DAY,
        "generated_at": _stamp(generated),
        "inspected": [],
        "risks": [],
        "profiles": {
            "basic": {
                "present": True,
                "incomplete": False,
                "finished_at": _stamp(basic_done),
            },
            "standard": {
                "present": True,
                "incomplete": False,
                "finished_at": _stamp(standard_done),
            },
        },
    }
    analysis = root / "reports" / _DAY / "analysis.json"
    html = root / "reports" / _DAY / "daily_inspection.html"
    _write_json(analysis, payload)
    html.write_text("<html></html>", encoding="utf-8")
    _touch(analysis, generated)
    _touch(html, generated)


def _index(
    root: Path,
    *,
    rebuilt: datetime,
    basic_failed: int = 0,
    has_analysis: int = 1,
    day: str = _DAY,
) -> None:
    path = root / "data" / "cockpit.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE day_index (
          day TEXT PRIMARY KEY,
          has_analysis_json INTEGER,
          has_daily_inspection_html INTEGER,
          has_registration_xlsx INTEGER,
          rebuilt_at TEXT,
          basic_eligible INTEGER,
          basic_attempted INTEGER,
          basic_succeeded INTEGER,
          basic_failed INTEGER,
          standard_eligible INTEGER,
          standard_attempted INTEGER,
          standard_succeeded INTEGER,
          standard_failed INTEGER
        )
        """
    )
    conn.execute(
        """
        INSERT INTO day_index VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            day,
            has_analysis,
            1,
            1,
            _stamp(rebuilt),
            22,
            22,
            22 - basic_failed,
            basic_failed,
            22,
            22,
            22,
            0,
        ),
    )
    conn.commit()
    conn.close()


def _xlsx(root: Path, moment: datetime) -> None:
    path = root / "reports" / _DAY / "registration.xlsx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"PK-synthetic")
    _touch(path, moment)


def _approved(path: Path) -> None:
    path.write_text(
        "approved: true\nallow_fallback: false\ntimeout_seconds: 1\n"
        "targets:\n  - host: probe.invalid\n    port: 9\n",
        encoding="utf-8",
    )


def _env(
    root: Path,
    clock: FakeClock,
    runner,
    *,
    rules_path: Path | None = None,
    interval_seconds: float = 3600,
    max_checks: int = 12,
) -> RecoveryEnv:
    if rules_path is None:
        rules_path = root / "recovery.yaml"
        _approved(rules_path)
    return RecoveryEnv(
        repo=root,
        root=root,
        clock=clock,
        rules=load_rules(rules_path),
        probe=lambda host, port, timeout: True,
        runner=runner,
        interval_seconds=interval_seconds,
        max_checks=max_checks,
    )


def _no_date(commands: list[list[str]]) -> None:
    flat = [arg for argv in commands for arg in argv]
    if "--date" in flat or "--all-days" in flat or any(arg.startswith("--date=") for arg in flat):
        raise AssertionError(flat)


# The pipeline lock is a Windows kernel32 share-mode lock (aion.recovery.lock) and the wrappers are
# PowerShell 5.1: these suites only run on Windows (CI is windows-latest). On a macOS / Linux dev
# machine they skip instead of failing, so a plain `pytest tests` is green there too.
_WINDOWS_ONLY = unittest.skipUnless(sys.platform == "win32", "Windows-only: kernel32 lock / PowerShell wrappers")


@_WINDOWS_ONLY
class TestLocks(unittest.TestCase):
    def test_second_open_fails_and_same_object_does_not_wait(self) -> None:
        root = Path(tempfile.mkdtemp())
        path = pipeline_lock_path(root)
        first = ExclusiveFileLock(path)
        second = ExclusiveFileLock(path)
        token = first.try_acquire()
        self.assertIsNotNone(token)
        assert token is not None
        started = datetime.now()
        self.assertIsNone(second.try_acquire())
        self.assertLess((datetime.now() - started).total_seconds(), 2)
        with self.assertRaises(LockReentryError):
            first.try_acquire()
        note = path.with_name(path.name + ".note.json")
        note.write_text(json.dumps({"pid": 4}), encoding="utf-8")
        self.assertIsNone(second.try_acquire())
        token.release()
        note.write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
        again = second.try_acquire()
        self.assertIsNotNone(again)
        assert again is not None
        again.release()

    def test_child_keeps_lock_after_parent_releases(self) -> None:
        root = Path(tempfile.mkdtemp())
        path = pipeline_lock_path(root)
        ready = root / "ready"
        stop = root / "stop"
        child = root / "child.py"
        child.write_text(
            "import pathlib,sys,time\n"
            "pathlib.Path(sys.argv[1]).write_text('ready')\n"
            "stop=pathlib.Path(sys.argv[2])\n"
            "for _ in range(200):\n"
            "    if stop.exists():\n"
            "        break\n"
            "    time.sleep(0.05)\n",
            encoding="utf-8",
        )
        holder = ExclusiveFileLock(path)
        token = holder.try_acquire()
        self.assertIsNotNone(token)
        assert token is not None
        proc = subprocess.Popen(
            [sys.executable, str(child), str(ready), str(stop)],
            close_fds=False,
        )
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not ready.exists():
                time.sleep(0.05)
            self.assertTrue(ready.exists())
            token.release()
            self.assertIsNone(ExclusiveFileLock(path).try_acquire())
            stop.write_text("x", encoding="utf-8")
            proc.wait(timeout=5)
            released = ExclusiveFileLock(path).try_acquire()
            self.assertIsNotNone(released)
            assert released is not None
            released.release()
        finally:
            stop.write_text("x", encoding="utf-8")
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)

    def test_coordinator_lock_is_a_different_file(self) -> None:
        root = Path(tempfile.mkdtemp())
        self.assertNotEqual(pipeline_lock_path(root), coordinator_lock_path(root))
        pipeline = ExclusiveFileLock(pipeline_lock_path(root))
        coord = ExclusiveFileLock(coordinator_lock_path(root))
        held = pipeline.try_acquire()
        self.assertIsNotNone(held)
        other = coord.try_acquire()
        self.assertIsNotNone(other)
        assert held is not None and other is not None
        held.release()
        other.release()


class TestProbe(unittest.TestCase):
    def test_missing_and_unapproved_do_not_call_probe(self) -> None:
        root = Path(tempfile.mkdtemp())
        missing = load_rules(root / "nope.yaml")
        called = {"n": 0}

        def boom(host: str, port: int, timeout: float) -> bool:
            called["n"] += 1
            raise AssertionError("probe called")

        self.assertFalse(evaluate(missing, boom).ok)
        self.assertEqual(evaluate(missing, boom).reason, "probe_unconfigured")
        example = load_rules(_ROOT / "config" / "recovery.example.yaml")
        self.assertFalse(evaluate(example, boom).ok)
        self.assertEqual(called["n"], 0)

    def test_fallback_is_off_unless_allowed(self) -> None:
        root = Path(tempfile.mkdtemp())
        path = root / "recovery.yaml"
        path.write_text(
            "approved: true\nallow_fallback: false\ntimeout_seconds: 1\n"
            "targets:\n  - {host: first.invalid, port: 9}\n  - {host: second.invalid, port: 9}\n",
            encoding="utf-8",
        )
        seen: list[str] = []

        def probe(host: str, port: int, timeout: float) -> bool:
            seen.append(host)
            return False

        result = evaluate(load_rules(path), probe)
        self.assertFalse(result.ok)
        self.assertEqual(seen, ["first.invalid"])
        path.write_text(
            "approved: true\nallow_fallback: true\ntimeout_seconds: 1\n"
            "targets:\n  - {host: first.invalid, port: 9}\n  - {host: second.invalid, port: 9}\n",
            encoding="utf-8",
        )

        def second(host: str, port: int, timeout: float) -> bool:
            seen.append(host)
            return host == "second.invalid"

        seen.clear()
        self.assertTrue(evaluate(load_rules(path), second).ok)
        self.assertEqual(seen, ["first.invalid", "second.invalid"])

    def test_tcp_probe_uses_a_local_listener_only(self) -> None:
        import socket

        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        try:
            self.assertTrue(tcp_probe("127.0.0.1", port, 1))
        finally:
            server.close()


class TestStateMachine(unittest.TestCase):
    def test_exit_1_full_batch_is_complete(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
        decision = classify_stage(root, _DAY, "basic")
        self.assertEqual(decision.kind, "complete")
        self.assertEqual(decision.reason, "batch_complete")

    def test_ambiguous_collection_shapes(self) -> None:
        done = datetime(2026, 10, 16, 2, 39, 0)
        extra = datetime(2026, 10, 16, 2, 50, 0)
        cases: tuple[tuple[str, bool, datetime | None, str], ...] = (
            ("open", True, None, "start_without_exit"),
            ("twice", False, extra, "duplicate_start"),
        )
        for name, open_start, extra_start, reason in cases:
            with self.subTest(name=name):
                root = Path(tempfile.mkdtemp())
                _summary(root, "basic", moment=done, failed=1)
                _log(
                    root,
                    "basic",
                    start=done - timedelta(minutes=9),
                    end=done,
                    code=1,
                    open_start=open_start,
                    extra_start=extra_start,
                )
                decision = classify_stage(root, _DAY, "basic")
                self.assertEqual(decision.kind, "ambiguous")
                self.assertEqual(decision.reason, reason)

    def test_meta_without_summary_is_ambiguous(self) -> None:
        root = Path(tempfile.mkdtemp())
        meta = root / "data" / _DAY / "dev-01" / "meta_standard.json"
        _write_json(meta, {"profile": "standard", "success": True})
        decision = classify_stage(root, _DAY, "standard")
        self.assertEqual((decision.kind, decision.reason), ("ambiguous", "meta_without_summary"))

    def test_partial_summary_is_ambiguous(self) -> None:
        root = Path(tempfile.mkdtemp())
        _summary(root, "basic", moment=datetime(2026, 10, 16, 2, 39, 0))
        path = root / "data" / _DAY / "summary_basic.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["attempted_count"] = 21
        payload["not_attempted_count"] = 1
        path.write_text(json.dumps(payload), encoding="utf-8")
        decision = classify_stage(root, _DAY, "basic")
        self.assertEqual(decision.kind, "ambiguous")

    def test_exit_disagrees_with_summary(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=0)
        decision = classify_stage(root, _DAY, "basic")
        self.assertEqual(decision.reason, "exit_summary_conflict")


@_WINDOWS_ONLY
class TestUnreadableLogs(unittest.TestCase):
    """P1: a stage log that exists but cannot be read is never an empty log."""

    def _complete_day(self, root: Path) -> None:
        basic_done = datetime(2026, 10, 16, 2, 39, 0)
        standard_done = datetime(2026, 10, 16, 3, 33, 0)
        report_at = datetime(2026, 10, 16, 4, 0, 3)
        registered = datetime(2026, 10, 16, 4, 15, 2)
        _summary(root, "basic", moment=basic_done, failed=1)
        _log(root, "basic", start=basic_done - timedelta(minutes=9), end=basic_done, code=1)
        _summary(root, "standard", moment=standard_done)
        _log(root, "standard", start=standard_done - timedelta(minutes=3), end=standard_done, code=0)
        _report_files(root, report_at, basic_done, standard_done)
        _log(root, "report", start=report_at, end=report_at, code=0)
        _xlsx(root, registered)
        _index(root, rebuilt=registered, basic_failed=1)
        _log(root, "registration", start=registered, end=registered, code=0)

    def test_parse_wrapper_log_reports_read_errors(self) -> None:
        root = Path(tempfile.mkdtemp())
        path = stage_log_path(root, "basic", _DAY)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[2026-10-16 02:30:00] start python=py cwd=repo\n", encoding="utf-8")
        holder = ExclusiveFileLock(path).try_acquire()
        self.assertIsNotNone(holder)
        parse = parse_wrapper_log(path)
        self.assertFalse(parse.missing)
        self.assertTrue(parse.error)
        self.assertEqual(parse.starts, ())
        self.assertEqual(parse.exits, ())
        assert holder is not None
        holder.release()
        clean = parse_wrapper_log(path)
        self.assertFalse(clean.error)
        self.assertEqual(len(clean.starts), 1)
        # Broken encoding is a read error too, not an empty log.
        path.write_bytes(b"\xff\xfe not utf-8\n")
        broken = parse_wrapper_log(path)
        self.assertTrue(broken.error)
        self.assertFalse(broken.missing)

    def test_unreadable_collection_log_is_ambiguous_despite_a_valid_summary(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
        holder = ExclusiveFileLock(stage_log_path(root, "basic", _DAY)).try_acquire()
        self.assertIsNotNone(holder)
        decision = classify_stage(root, _DAY, "basic")
        assert holder is not None
        holder.release()
        self.assertEqual((decision.kind, decision.reason), ("ambiguous", "log_unreadable"))
        # Readable again, the same artifacts classify as complete.
        self.assertEqual(classify_stage(root, _DAY, "basic").kind, "complete")

    def test_unreadable_report_log_is_ambiguous(self) -> None:
        root = Path(tempfile.mkdtemp())
        self._complete_day(root)
        holder = ExclusiveFileLock(stage_log_path(root, "report", _DAY)).try_acquire()
        self.assertIsNotNone(holder)
        decision = classify_stage(root, _DAY, "report")
        assert holder is not None
        holder.release()
        self.assertEqual((decision.kind, decision.reason), ("ambiguous", "log_unreadable"))
        self.assertEqual(classify_stage(root, _DAY, "report").kind, "complete")

    def test_unreadable_registration_log_is_ambiguous(self) -> None:
        root = Path(tempfile.mkdtemp())
        self._complete_day(root)
        holder = ExclusiveFileLock(stage_log_path(root, "registration", _DAY)).try_acquire()
        self.assertIsNotNone(holder)
        decision = classify_stage(root, _DAY, "registration")
        assert holder is not None
        holder.release()
        self.assertEqual((decision.kind, decision.reason), ("ambiguous", "log_unreadable"))
        self.assertEqual(classify_stage(root, _DAY, "registration").kind, "complete")

    def test_coordinator_stops_on_an_unreadable_collection_log(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []
        holder = ExclusiveFileLock(stage_log_path(root, "basic", _DAY)).try_acquire()
        self.assertIsNotNone(holder)
        env = _env(root, clock, lambda commands: calls.append(commands) or 0)
        outcome = run_check(env)
        assert holder is not None
        holder.release()
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "log_unreadable")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(calls, [])


def _chain_runner(root: Path, clock: FakeClock, calls: list[list[list[str]]]):
    """A fake runner that completes the stage it is asked to run."""

    def runner(commands: list[list[str]]) -> int:
        _no_date(commands)
        calls.append(commands)
        moment = clock.now()
        blob = " ".join(commands[0])
        if "--profile basic" in blob:
            _summary(root, "basic", moment=moment, failed=1)
            return 1
        if "--profile standard" in blob:
            _summary(root, "standard", moment=moment)
            return 0
        if "generate_daily_report.py" in blob:
            basic_done = _finished(root, "basic")
            standard_done = _finished(root, "standard")
            _report_files(root, moment, basic_done, standard_done)
            return 0
        if "generate_registration.py" in commands[0][1]:
            _xlsx(root, moment)
            basic = _load_counts(root, "basic")
            _index(root, rebuilt=moment, basic_failed=basic)
            return 0
        raise AssertionError(commands)

    return runner


@_WINDOWS_ONLY
class TestCoordinator(unittest.TestCase):
    def _runner(self, root: Path, clock: FakeClock, calls: list[list[list[str]]]):
        return _chain_runner(root, clock, calls)

    def test_chain_after_standard_was_locked_then_released(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []
        state = {"phase": 0, "held": None}

        def on_sleep(active: FakeClock) -> None:
            if state["phase"] == 0:
                state["held"] = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
                state["phase"] = 1
            elif state["phase"] == 1:
                held = state["held"]
                assert held is not None
                held.release()
                state["phase"] = 2

        clock.on_sleep = on_sleep
        env = _env(root, clock, self._runner(root, clock, calls))
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_OK)
        self.assertEqual(outcome.action, "noop")
        kinds = [_kind(call) for call in calls]
        self.assertEqual(kinds, ["basic", "standard", "report", "registration"])
        self.assertGreaterEqual(state["phase"], 2)
        self.assertTrue(all("--date" not in arg for call in calls for argv in call for arg in argv))
        self.assertTrue(all("--all-days" not in arg for call in calls for argv in call for arg in argv))

    def test_coordinator_lock_conflict_can_be_retried(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []
        held = ExclusiveFileLock(coordinator_lock_path(root)).try_acquire()
        self.assertIsNotNone(held)
        env = _env(root, clock, self._runner(root, clock, calls))
        blocked = run_check(env)
        self.assertEqual(blocked.code, EXIT_LOCK)
        self.assertEqual(blocked.reason, "coordinator_busy")
        self.assertEqual(calls, [])
        assert held is not None
        held.release()
        outcome = run_check(env)
        self.assertEqual(outcome.action, "noop")
        self.assertEqual([_kind(call) for call in calls], ["basic", "standard", "report", "registration"])

    def test_two_coordinators_one_enters(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 1, 0, 0))
        entered: list[str] = []
        gate = threading.Event()

        def runner(commands: list[list[str]]) -> int:
            entered.append("run")
            return 0

        env = _env(root, clock, runner)
        first = ExclusiveFileLock(coordinator_lock_path(root))
        token = first.try_acquire()
        self.assertIsNotNone(token)

        def other() -> None:
            result = run_check(env)
            entered.append(f"code={result.code}")
            gate.set()

        thread = threading.Thread(target=other)
        thread.start()
        self.assertTrue(gate.wait(2))
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(entered, ["code=3"])
        assert token is not None
        token.release()

    def test_pipeline_busy_does_not_run_the_stage_or_deadlock(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []
        held = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
        env = _env(root, clock, self._runner(root, clock, calls))
        started = datetime.now()
        outcome = run_check(env)
        self.assertLess((datetime.now() - started).total_seconds(), 2)
        self.assertEqual(outcome.code, EXIT_LOCK)
        self.assertEqual(outcome.reason, "pipeline_busy")
        self.assertEqual(calls, [])
        log = stage_log_path(root, "basic", _DAY).read_text(encoding="utf-8")
        self.assertIn("skip=lock reason=pipeline_busy", log)
        self.assertNotIn("] start ", log)
        assert held is not None
        held.release()

    def test_basic_21_of_22_is_not_collected_again(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(root, clock, self._runner(root, clock, calls))
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_OK)
        self.assertNotIn("basic", [_kind(call) for call in calls])
        self.assertEqual([_kind(call) for call in calls][0], "standard")

    def test_ambiguous_stops_without_a_stage(self) -> None:
        specs = (
            "open",
            "meta",
            "twice",
            "early-report",
            "index",
        )
        for spec in specs:
            with self.subTest(spec=spec):
                root = Path(tempfile.mkdtemp())
                done = datetime(2026, 10, 16, 2, 39, 0)
                later = datetime(2026, 10, 16, 3, 33, 0)
                report_at = datetime(2026, 10, 16, 4, 0, 3)
                if spec == "meta":
                    _write_json(root / "data" / _DAY / "dev-01" / "meta_basic.json", {"success": False})
                else:
                    _summary(root, "basic", moment=done, failed=1)
                    if spec == "open":
                        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1, open_start=True)
                    elif spec == "twice":
                        _log(
                            root,
                            "basic",
                            start=done - timedelta(minutes=9),
                            end=done,
                            code=1,
                            extra_start=done + timedelta(minutes=5),
                        )
                    else:
                        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
                        _summary(root, "standard", moment=later)
                        _log(root, "standard", start=later - timedelta(minutes=3), end=later, code=0)
                        if spec == "early-report":
                            _report_files(root, done - timedelta(hours=1), done, later)
                            _log(root, "report", start=report_at, end=report_at, code=0)
                        if spec == "index":
                            _report_files(root, report_at, done, later)
                            _log(root, "report", start=report_at, end=report_at, code=0)
                            _xlsx(root, report_at + timedelta(minutes=15))
                            _index(root, rebuilt=report_at + timedelta(minutes=15), basic_failed=1, has_analysis=0)
                clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
                calls: list[list[list[str]]] = []

                def runner(commands: list[list[str]]) -> int:
                    _no_date(commands)
                    calls.append(commands)
                    return 0

                env = _env(root, clock, runner)
                outcome = run_check(env)
                if spec == "early-report":
                    self.assertEqual([_kind(call) for call in calls], ["report"])
                    self.assertEqual(outcome.code, EXIT_CLOSED)
                    self.assertNotIn("registration", [_kind(call) for call in calls])
                elif spec == "index":
                    self.assertEqual([_kind(call) for call in calls], ["registration"])
                    self.assertEqual(outcome.code, EXIT_CLOSED)
                    flat = [arg for call in calls for argv in call for arg in argv]
                    self.assertNotIn("--all-days", flat)
                    self.assertNotIn("--date", flat)
                else:
                    self.assertEqual(calls, [])
                    self.assertEqual(outcome.code, EXIT_CLOSED)

    def test_complete_day_is_a_noop(self) -> None:
        root = Path(tempfile.mkdtemp())
        basic_done = datetime(2026, 10, 16, 2, 39, 0)
        standard_done = datetime(2026, 10, 16, 3, 33, 0)
        report_at = datetime(2026, 10, 16, 4, 0, 3)
        registered = datetime(2026, 10, 16, 4, 15, 2)
        _summary(root, "basic", moment=basic_done, failed=1)
        _log(root, "basic", start=basic_done - timedelta(minutes=9), end=basic_done, code=1)
        _summary(root, "standard", moment=standard_done)
        _log(root, "standard", start=standard_done - timedelta(minutes=3), end=standard_done, code=0)
        _report_files(root, report_at, basic_done, standard_done)
        _log(root, "report", start=report_at, end=report_at, code=0)
        _xlsx(root, registered)
        _index(root, rebuilt=registered, basic_failed=1)
        _log(root, "registration", start=registered, end=registered, code=0)
        sentinel = root / "data" / _DAY / "summary_basic.json"
        before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        clock = FakeClock(datetime(2026, 10, 16, 12, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(root, clock, self._runner(root, clock, calls))
        first = run_check(env)
        second = run_check(env)
        self.assertEqual(first.action, "noop")
        self.assertEqual(second.action, "noop")
        self.assertEqual(calls, [])
        self.assertEqual(hashlib.sha256(sentinel.read_bytes()).hexdigest(), before)
        self.assertFalse((root / "data" / "cockpit.sqlite-wal").exists())

    def test_midnight_stops_and_does_not_touch_the_previous_day(self) -> None:
        root = Path(tempfile.mkdtemp())
        past = root / "data" / _PAST / "summary_standard.json"
        _write_json(past, {"profile": "standard", "mode": "all"})
        digest = hashlib.sha256(past.read_bytes()).hexdigest()
        clock = FakeClock(datetime(2026, 10, 16, 23, 50, 0))

        def runner(commands: list[list[str]]) -> int:
            _no_date(commands)
            clock.moment = datetime(2026, 10, 17, 0, 10, 0)
            _summary(root, "basic", moment=datetime(2026, 10, 16, 23, 50, 0), failed=0)
            return 0

        env = _env(root, clock, runner)
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "date_changed")
        self.assertEqual(outcome.ran, ("basic",))
        self.assertEqual(hashlib.sha256(past.read_bytes()).hexdigest(), digest)
        self.assertTrue(all("--date" not in arg for argv in outcome.commands for arg in argv))

    def test_not_due_does_not_start_standard(self) -> None:
        root = Path(tempfile.mkdtemp())
        done = datetime(2026, 10, 16, 2, 39, 0)
        _summary(root, "basic", moment=done, failed=1)
        _log(root, "basic", start=done - timedelta(minutes=9), end=done, code=1)
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(root, clock, self._runner(root, clock, calls))
        outcome = run_check(env)
        self.assertEqual(outcome.action, "wait")
        self.assertEqual(outcome.stage, "standard")
        self.assertEqual(calls, [])

    def test_unconfigured_probe_refuses_before_runner(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []

        def boom(host: str, port: int, timeout: float) -> bool:
            raise AssertionError("probe called")

        env = RecoveryEnv(
            repo=root,
            root=root,
            clock=clock,
            rules=load_rules(root / "missing.yaml"),
            probe=boom,
            runner=lambda commands: calls.append(commands) or 0,
        )
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "probe_unconfigured")
        self.assertEqual(calls, [])
        log = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("probe_unconfigured", log)

    def test_commands_have_no_date_and_registration_skips_rebuild_on_exit_2(self) -> None:
        repo = _ROOT
        for stage in ("basic", "standard", "report", "registration"):
            commands = stage_commands(repo, stage)
            assert_allowed(commands)
            flat = [arg for argv in commands for arg in argv]
            self.assertNotIn("--date", flat)
            self.assertNotIn("--all-days", flat)
        self.assertIn("--all", stage_commands(repo, "basic")[0])
        self.assertIn("--no-markdown", stage_commands(repo, "report")[0])
        with self.assertRaises(CommandRejected):
            assert_allowed([[sys.executable, "collect.py", "--date", _PAST]])
        tmp = Path(tempfile.mkdtemp())
        scripts = tmp / "scripts"
        scripts.mkdir()
        marker = tmp / "rebuilt"
        (scripts / "generate_registration.py").write_text("import sys\nsys.exit(2)\n", encoding="utf-8")
        (scripts / "rebuild_cockpit_index.py").write_text(
            "from pathlib import Path\nPath(r'%s').write_text('x')\n" % marker,
            encoding="utf-8",
        )
        code = run_commands(
            [
                [sys.executable, str(scripts / "generate_registration.py")],
                [sys.executable, str(scripts / "rebuild_cockpit_index.py")],
            ],
            repo=tmp,
        )
        self.assertEqual(code, 2)
        self.assertFalse(marker.exists())

    def test_cli_rejects_date_flags(self) -> None:
        from aion.recovery import coordinator as coordinator_mod

        script = _ROOT / "scripts" / "recovery_check.py"
        text = script.read_text(encoding="utf-8")
        self.assertNotIn("--date", text)
        self.assertNotIn("--all-days", text)
        proc = subprocess.run(
            [sys.executable, str(script), "--date", _PAST],
            cwd=str(_ROOT),
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        proc_days = subprocess.run(
            [sys.executable, str(script), "--all-days"],
            cwd=str(_ROOT),
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
        self.assertEqual(proc_days.returncode, 2)
        self.assertIn("run_check", coordinator_mod.__dict__)


@_WINDOWS_ONLY
class TestLiveOpenStart(unittest.TestCase):
    """P1: an open start under a held pipeline lock is live, not an orphan."""

    def _write_open_start(self, root: Path) -> Path:
        running = datetime(2026, 10, 16, 2, 30, 5)
        log_path = stage_log_path(root, "basic", _DAY)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            f"[{_stamp(running)}] start python=py cwd=repo profile=basic --all\n",
            encoding="utf-8",
        )
        return log_path

    def test_open_start_with_a_live_stage_is_retryable(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []
        log_path = self._write_open_start(root)
        held = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
        self.assertIsNotNone(held)
        env = _env(root, clock, _chain_runner(root, clock, calls))
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_LOCK)
        self.assertEqual(outcome.action, "lock")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(outcome.reason, "stage_running")
        self.assertEqual(calls, [])
        text = log_path.read_text(encoding="utf-8")
        self.assertIn("skip=lock reason=stage_running stage=basic", text)
        self.assertNotIn("] exit=", text)
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("skip=lock reason=stage_running stage=basic", recovery)
        # The wrapper finishes: summary, exit line, then the lock goes free.
        _summary(root, "basic", moment=clock.now(), failed=1)
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{_stamp(clock.now())}] exit=1\n")
        assert held is not None
        held.release()
        later = run_check(env)
        self.assertEqual(later.code, EXIT_OK)
        self.assertEqual(later.action, "wait")
        self.assertEqual(later.stage, "standard")
        self.assertEqual(calls, [])
        self.assertEqual(later.ran, ())
        # The complete batch was never re-collected: still exactly one start.
        final = log_path.read_text(encoding="utf-8")
        self.assertEqual(final.count("] start "), 1)
        self.assertIn("] exit=1", final)

    def test_watch_waits_out_a_live_wrapper_then_finishes_the_rest(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []
        log_path = self._write_open_start(root)
        state = {"phase": 0, "held": None}

        def on_sleep(active: FakeClock) -> None:
            if state["phase"] == 0:
                state["phase"] = 1
                # The live wrapper completes while the coordinator waits.
                _summary(root, "basic", moment=active.now(), failed=1)
                with log_path.open("a", encoding="utf-8") as handle:
                    handle.write(f"[{_stamp(active.now())}] exit=1\n")
                held = state["held"]
                assert held is not None
                held.release()

        clock.on_sleep = on_sleep
        state["held"] = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
        env = _env(
            root,
            clock,
            _chain_runner(root, clock, calls),
            interval_seconds=300,
            max_checks=30,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_OK)
        self.assertEqual(outcome.action, "noop")
        self.assertEqual([_kind(call) for call in calls], ["standard", "report", "registration"])
        self.assertEqual(outcome.ran, ("standard", "report", "registration"))
        self.assertEqual(state["phase"], 1)
        self.assertEqual(clock.now(), datetime(2026, 10, 16, 4, 15, 0))
        # The coordinator never re-collected the wrapper's basic batch.
        final = log_path.read_text(encoding="utf-8")
        self.assertEqual(final.count("] start "), 1)
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("skip=lock reason=stage_running stage=basic", recovery)


@_WINDOWS_ONLY
class TestDateBoundaryAfterLock(unittest.TestCase):
    """P2: the frozen business day is re-validated after the pipeline lock."""

    def test_probe_crossing_midnight_stops_before_the_stage_runs(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 23, 58, 0))
        calls: list[list[list[str]]] = []

        def probe(host: str, port: int, timeout: float) -> bool:
            clock.moment = datetime(2026, 10, 17, 0, 1, 0)
            return True

        def runner(commands: list[list[str]]) -> int:
            _no_date(commands)
            calls.append(commands)
            return 0

        rules_path = root / "recovery.yaml"
        _approved(rules_path)
        env = RecoveryEnv(
            repo=root,
            root=root,
            clock=clock,
            rules=load_rules(rules_path),
            probe=probe,
            runner=runner,
        )
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "date_changed")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(calls, [])
        # Nothing was written for the frozen day: no start marker, no output log.
        self.assertFalse(stage_log_path(root, "basic", _DAY).exists())
        self.assertFalse((root / "logs" / f"recovery-basic-{_DAY}.log").exists())
        self.assertEqual(classify_stage(root, _DAY, "basic").kind, "not_started")
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=basic reason=date_changed", recovery)
        self.assertFalse((root / "logs" / "recovery-2026-10-17.log").exists())


@_WINDOWS_ONLY
class TestWatchBudget(unittest.TestCase):
    """P1: an exhausted budget with pending stages must not fake success."""

    def test_early_start_covers_all_four_stage_times(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 0, 5, 0))
        calls: list[list[list[str]]] = []
        env = _env(
            root,
            clock,
            _chain_runner(root, clock, calls),
            interval_seconds=300,
            max_checks=DEFAULT_MAX_CHECKS,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_OK)
        self.assertEqual(outcome.action, "noop")
        self.assertEqual(outcome.reason, "complete")
        self.assertEqual([_kind(call) for call in calls], ["basic", "standard", "report", "registration"])
        self.assertEqual(outcome.ran, ("basic", "standard", "report", "registration"))
        self.assertGreaterEqual(clock.now(), datetime(2026, 10, 16, 4, 15, 0))
        for stage in ("basic", "standard", "report", "registration"):
            text = (root / "logs" / f"recovery-{stage}-{_DAY}.log").read_text(encoding="utf-8")
            self.assertIn(f"recovery begin stage={stage} day={_DAY}", text, stage)
            self.assertIn(f"recovery end stage={stage}", text, stage)

    def test_watch_on_a_complete_day_is_noop(self) -> None:
        root = Path(tempfile.mkdtemp())
        basic_done = datetime(2026, 10, 16, 2, 39, 0)
        standard_done = datetime(2026, 10, 16, 3, 33, 0)
        report_at = datetime(2026, 10, 16, 4, 0, 3)
        registered = datetime(2026, 10, 16, 4, 15, 2)
        _summary(root, "basic", moment=basic_done, failed=1)
        _log(root, "basic", start=basic_done - timedelta(minutes=9), end=basic_done, code=1)
        _summary(root, "standard", moment=standard_done)
        _log(root, "standard", start=standard_done - timedelta(minutes=3), end=standard_done, code=0)
        _report_files(root, report_at, basic_done, standard_done)
        _log(root, "report", start=report_at, end=report_at, code=0)
        _xlsx(root, registered)
        _index(root, rebuilt=registered, basic_failed=1)
        _log(root, "registration", start=registered, end=registered, code=0)
        clock = FakeClock(datetime(2026, 10, 16, 12, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(root, clock, lambda commands: calls.append(commands) or 0, max_checks=5)
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_OK)
        self.assertEqual(outcome.action, "noop")
        self.assertEqual(calls, [])
        self.assertEqual(clock.slept, [])

    def test_exhausted_budget_in_wait_returns_non_success(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 0, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(
            root,
            clock,
            lambda commands: calls.append(commands) or 0,
            interval_seconds=300,
            max_checks=3,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.action, "stop")
        self.assertEqual(outcome.reason, "checks_exhausted")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(calls, [])
        # The final check does not sleep toward 02:30 and then exit.
        self.assertEqual(len(clock.slept), 2)
        log = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=basic reason=checks_exhausted pending_until=02:30", log)

    def test_last_check_does_not_sleep_into_the_target(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 2, 29, 0))
        calls: list[list[list[str]]] = []
        env = _env(
            root,
            clock,
            lambda commands: calls.append(commands) or 0,
            interval_seconds=300,
            max_checks=1,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "checks_exhausted")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(clock.slept, [])
        self.assertEqual(calls, [])
        self.assertEqual(clock.now(), datetime(2026, 10, 16, 2, 29, 0))

    def test_sleep_to_a_target_is_always_followed_by_a_check(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 2, 29, 0))
        calls: list[list[list[str]]] = []
        env = _env(
            root,
            clock,
            _chain_runner(root, clock, calls),
            interval_seconds=300,
            max_checks=2,
        )
        outcome = run_watch(env)
        # The wait slept to 02:30 and the next check really ran basic.
        self.assertEqual([_kind(call) for call in calls], ["basic"])
        self.assertEqual(clock.slept, [60.0])
        # The budget then ran out with standard still pending: non-success.
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "checks_exhausted")
        self.assertEqual(outcome.stage, "standard")
        log = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=standard reason=checks_exhausted pending_until=03:30", log)

    def test_lock_conflict_exhaustion_stays_retryable(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 10, 0, 0))
        calls: list[list[list[str]]] = []
        held = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
        self.assertIsNotNone(held)
        env = _env(
            root,
            clock,
            lambda commands: calls.append(commands) or 0,
            interval_seconds=300,
            max_checks=2,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_LOCK)
        self.assertEqual(outcome.reason, "retries_exhausted")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(calls, [])
        log = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=basic reason=retries_exhausted", log)
        assert held is not None
        held.release()

    def test_watch_stops_at_midnight_during_a_lock_sleep(self) -> None:
        root = Path(tempfile.mkdtemp())
        past = root / "data" / _PAST / "summary_standard.json"
        _write_json(past, {"profile": "standard", "mode": "all"})
        digest = hashlib.sha256(past.read_bytes()).hexdigest()
        clock = FakeClock(datetime(2026, 10, 16, 23, 55, 0))
        calls: list[list[list[str]]] = []
        held = ExclusiveFileLock(pipeline_lock_path(root)).try_acquire()
        self.assertIsNotNone(held)
        env = _env(
            root,
            clock,
            lambda commands: calls.append(commands) or 0,
            interval_seconds=600,
            max_checks=6,
        )
        outcome = run_watch(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "date_changed")
        self.assertEqual(calls, [])
        self.assertEqual(clock.now().date().isoformat(), "2026-10-17")
        self.assertFalse((root / "logs" / "recovery-2026-10-17.log").exists())
        self.assertEqual(hashlib.sha256(past.read_bytes()).hexdigest(), digest)
        assert held is not None
        held.release()


@_WINDOWS_ONLY
class TestStageOutputLog(unittest.TestCase):
    """P2: recovery runs persist stage stdout/stderr outside the marker log."""

    def test_stdout_and_stderr_are_persisted_and_separate(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []

        def runner(commands: list[list[str]]) -> int:
            _no_date(commands)
            calls.append(commands)
            print("basic stdout marker")
            print("basic stderr marker", file=sys.stderr)
            print("[2026-10-16 03:00:00] start python=fake cwd=fake poisoned")
            _summary(root, "basic", moment=clock.now())
            return 0

        env = _env(root, clock, runner)
        outcome = run_check(env)
        self.assertEqual(outcome.action, "wait")
        self.assertEqual(outcome.stage, "standard")
        self.assertEqual([_kind(call) for call in calls], ["basic"])
        out_text = (root / "logs" / f"recovery-basic-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("basic stdout marker", out_text)
        self.assertIn("basic stderr marker", out_text)
        self.assertIn(f"recovery begin stage=basic day={_DAY}", out_text)
        self.assertIn("recovery end stage=basic exit=0", out_text)
        daily = stage_log_path(root, "basic", _DAY).read_text(encoding="utf-8")
        self.assertIn("] start ", daily)
        self.assertIn("] exit=0", daily)
        self.assertNotIn("stdout marker", daily)
        self.assertNotIn("poisoned", daily)
        # The marker log still parses as exactly one wrapper run.
        decision = classify_stage(root, _DAY, "basic")
        self.assertEqual(decision.kind, "complete")
        # The coordinator record links to the stage output log.
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn(f"stage_output stage=basic file=recovery-basic-{_DAY}.log", recovery)
        self.assertIn("action=ran stage=basic exit=0", recovery)

    def test_unwritable_output_log_stops_before_the_stage_runs(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "logs").mkdir()
        # A directory at the log path makes the append open fail.
        (root / "logs" / f"recovery-basic-{_DAY}.log").mkdir()
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []
        env = _env(root, clock, lambda commands: calls.append(commands) or 0)
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "stage_log_open_error")
        self.assertEqual(outcome.stage, "basic")
        self.assertEqual(calls, [])
        # No start marker: the stage stays not_started and retryable.
        self.assertFalse(stage_log_path(root, "basic", _DAY).exists())
        self.assertEqual(classify_stage(root, _DAY, "basic").kind, "not_started")
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=basic reason=stage_log_open_error", recovery)

    def test_runner_error_records_exit_and_output_without_faking_success(self) -> None:
        root = Path(tempfile.mkdtemp())
        clock = FakeClock(datetime(2026, 10, 16, 3, 0, 0))
        calls: list[list[list[str]]] = []

        def runner(commands: list[list[str]]) -> int:
            calls.append(commands)
            print("basic partial output")
            raise RuntimeError("boom")

        env = _env(root, clock, runner)
        outcome = run_check(env)
        self.assertEqual(outcome.code, EXIT_CLOSED)
        self.assertEqual(outcome.reason, "runner_error")
        self.assertEqual(outcome.stage, "basic")
        recovery = (root / "logs" / f"recovery-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("action=stop stage=basic reason=runner_error:RuntimeError", recovery)
        daily = stage_log_path(root, "basic", _DAY).read_text(encoding="utf-8")
        self.assertIn("] start ", daily)
        self.assertIn("] exit=1", daily)
        out_text = (root / "logs" / f"recovery-basic-{_DAY}.log").read_text(encoding="utf-8")
        self.assertIn("basic partial output", out_text)
        self.assertIn("recovery end stage=basic exit=1", out_text)
        # No summary on disk: the day must not look complete.
        self.assertEqual(classify_stage(root, _DAY, "basic").reason, "finished_without_summary")


def _within(path: Path, root: Path) -> bool:
    resolved = path.resolve()
    base = root.resolve()
    return resolved == base or base in resolved.parents


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_wrapper_fingerprints(day: str) -> dict[str, str | None]:
    """Hashes of the source-tree files a wrapper lock skip would touch."""
    recovery = _ROOT / "temp" / "recovery"
    logs = _ROOT / "logs"
    paths = (
        recovery / "pipeline-skips.log",
        recovery / "pipeline.lock",
        recovery / "coordinator.lock",
        logs / f"basic-all-{day}.log",
        logs / f"standard-all-{day}.log",
        logs / f"report-daily-{day}.log",
        logs / f"registration-{day}.log",
    )
    return {str(path): _sha256_file(path) for path in paths}


@_WINDOWS_ONLY
class TestWrappers(unittest.TestCase):
    def test_wrappers_lock_before_start_and_do_not_pass_date(self) -> None:
        scripts = _ROOT / "scripts"
        expected = {
            "run_basic_all.ps1": "basic-all",
            "run_standard_all.ps1": "standard-all",
            "run_report_daily.ps1": "report-daily",
            "run_registration_daily.ps1": "registration",
        }
        lock_expr = 'Join-Path $RepoRoot "temp\\recovery\\pipeline.lock"'
        for name, prefix in expected.items():
            text = (scripts / name).read_text(encoding="utf-8")
            self.assertLess(text.index("Enter-AionExclusiveLock"), text.index("start python="), name)
            self.assertLess(text.index("exit 3"), text.index("start python="), name)
            self.assertIn(lock_expr, text, name)
            self.assertIn("skip=lock", (scripts / "_pipeline_lock.ps1").read_text(encoding="utf-8"))
            self.assertNotIn("--date", text, name)
            self.assertNotIn("--all-days", text, name)
            self.assertIn(prefix, text, name)
            self.assertIn("Get-AionDataRoot", text, name)
        recovery = (scripts / "run_recovery_check.ps1").read_text(encoding="utf-8")
        self.assertNotIn("Register-ScheduledTask", recovery)
        self.assertNotIn("--date", recovery)
        self.assertNotIn("--all-days", recovery)
        registration = (scripts / "run_registration_daily.ps1").read_text(encoding="utf-8")
        self.assertLess(
            registration.index("generate_registration.py"),
            registration.index("rebuild_cockpit_index.py"),
        )
        self.assertIn("$RegCode -eq 2", registration)
        self.assertNotIn("collect.py", registration)

    def test_held_pipeline_lock_skips_wrapper_before_python_stage(self) -> None:
        # $PSScriptRoot's parent is the repo root. Copy the real wrapper into a
        # temp repo so the lock, skip log, and stage log cannot land in this tree.
        root = Path(tempfile.mkdtemp(prefix="lan131-wrapper-"))
        self.assertFalse(_within(root, _ROOT), root)
        scripts = root / "scripts"
        scripts.mkdir()
        source_scripts = _ROOT / "scripts"
        for name in ("run_basic_all.ps1", "_pipeline_lock.ps1"):
            shutil.copyfile(source_scripts / name, scripts / name)
        wrapper = scripts / "run_basic_all.ps1"
        prod_wrapper = source_scripts / "run_basic_all.ps1"
        self.assertEqual(wrapper.read_bytes(), prod_wrapper.read_bytes())
        self.assertTrue(_within(wrapper, root))
        self.assertFalse(_within(wrapper, _ROOT))
        self.assertNotEqual(wrapper.resolve(), prod_wrapper.resolve())
        # Reached only after the lock and the start line. Must stay uncalled.
        invoked = root / "collector-stage-invoked"
        (scripts / "collect.py").write_text(
            "import pathlib, sys\n"
            f"pathlib.Path({str(invoked)!r}).write_text('called', encoding='utf-8')\n"
            "raise SystemExit(0)\n",
            encoding="utf-8",
        )
        day = datetime.now().strftime("%Y-%m-%d")
        before = _source_wrapper_fingerprints(day)
        held = pipeline_lock_path(root)
        self.assertTrue(_within(held, root))
        self.assertFalse(_within(held, _ROOT))
        lock = ExclusiveFileLock(held)
        token = lock.try_acquire()
        self.assertIsNotNone(token)
        env = os.environ.copy()
        env.pop("AION_DATA_ROOT", None)
        command = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(wrapper),
        ]
        self.assertNotIn(str(source_scripts), "\n".join(command))
        try:
            proc = subprocess.run(
                command,
                cwd=str(root),
                env=env,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=60,
                check=False,
            )
        finally:
            assert token is not None
            token.release()
        self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
        self.assertIn("pipeline_busy", proc.stdout)
        self.assertIn("skip=lock reason=pipeline_busy stage=basic", proc.stdout)
        self.assertNotIn("] start ", proc.stdout)
        skip_log = root / "temp" / "recovery" / "pipeline-skips.log"
        stage_log = root / "logs" / f"basic-all-{day}.log"
        prod_skip = _ROOT / "temp" / "recovery" / "pipeline-skips.log"
        prod_stage = _ROOT / "logs" / f"basic-all-{day}.log"
        self.assertNotEqual(skip_log.resolve(), prod_skip.resolve())
        self.assertNotEqual(stage_log.resolve(), prod_stage.resolve())
        for path in (skip_log, stage_log, held):
            self.assertTrue(path.is_file(), path)
            self.assertTrue(_within(path, root), path)
            self.assertFalse(_within(path, _ROOT), path)
        skip_text = skip_log.read_text(encoding="utf-8-sig")
        stage_text = stage_log.read_text(encoding="utf-8-sig")
        self.assertIn("skip=lock reason=pipeline_busy stage=basic", skip_text)
        self.assertIn("skip=lock reason=pipeline_busy stage=basic", stage_text)
        self.assertNotIn("] start ", stage_text)
        self.assertFalse(invoked.exists())
        self.assertFalse((root / "scripts" / "_data_root.ps1").exists())
        self.assertEqual(_source_wrapper_fingerprints(day), before)


def _finished(root: Path, profile: str) -> datetime:
    payload = json.loads((root / "data" / _DAY / f"summary_{profile}.json").read_text(encoding="utf-8"))
    return datetime.strptime(payload["finished_at"], "%Y-%m-%d %H:%M:%S")


def _load_counts(root: Path, profile: str) -> int:
    payload = json.loads((root / "data" / _DAY / f"summary_{profile}.json").read_text(encoding="utf-8"))
    return int(payload["failed_count"])


def _kind(commands: list[list[str]]) -> str:
    blob = " ".join(commands[0])
    if "--profile basic" in blob:
        return "basic"
    if "--profile standard" in blob:
        return "standard"
    if "generate_daily_report.py" in blob:
        return "report"
    if "generate_registration.py" in blob:
        return "registration"
    return blob


if __name__ == "__main__":
    unittest.main()
