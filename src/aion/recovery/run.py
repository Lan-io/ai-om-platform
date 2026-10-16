"""Stage commands and in-process execution.

The argv lists are the daily commands with no ``--date`` and no ``--all-days``.
The coordinator runs them in this process after it holds the pipeline lock.
It does not start the PowerShell wrappers, which take that same lock themselves.
"""

from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

_BANNED = ("--date", "--all-days")


class CommandRejected(RuntimeError):
    """A stage command would backfill a day or scan every day."""


def stage_commands(repo: Path, stage: str) -> list[list[str]]:
    py = sys.executable
    root = Path(repo)
    scripts = root / "scripts"
    if stage == "basic":
        commands = [[py, str(scripts / "collect.py"), "--profile", "basic", "--all"]]
    elif stage == "standard":
        commands = [[py, str(scripts / "collect.py"), "--profile", "standard", "--all"]]
    elif stage == "report":
        commands = [[py, str(scripts / "generate_daily_report.py"), "--no-markdown"]]
    elif stage == "registration":
        commands = [
            [py, str(scripts / "generate_registration.py")],
            [py, str(scripts / "rebuild_cockpit_index.py")],
        ]
    else:
        raise CommandRejected(f"unknown stage {stage}")
    assert_allowed(commands)
    return commands


def assert_allowed(commands: list[list[str]]) -> None:
    for argv in commands:
        for arg in argv:
            if arg in _BANNED or arg.startswith("--date=") or arg.startswith("--all-days="):
                raise CommandRejected(arg)


def run_commands(commands: list[list[str]], *, repo: Path) -> int:
    """Run the stage scripts in-process. Registration exit 2 skips the rebuild."""
    assert_allowed(commands)
    previous = Path.cwd()
    os.chdir(repo)
    try:
        if (
            len(commands) == 2
            and Path(commands[0][1]).name == "generate_registration.py"
        ):
            first = _run_one(commands[0])
            if first == 2:
                return 2
            second = _run_one(commands[1])
            return first if first > second else second
        if len(commands) != 1:
            raise CommandRejected("unexpected command list")
        return _run_one(commands[0])
    finally:
        os.chdir(previous)


def _run_one(argv: list[str]) -> int:
    script = argv[1]
    old = sys.argv[:]
    sys.argv = [script, *argv[2:]]
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:
        return _exit_code(exc.code)
    finally:
        sys.argv = old
    return 0


def _exit_code(code: object) -> int:
    if code is None:
        return 0
    if isinstance(code, int) and not isinstance(code, bool):
        return code
    return 1
