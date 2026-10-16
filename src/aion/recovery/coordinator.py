"""One recovery check, or a bounded loop of checks, for the local business day.

Each check reads the day's artifacts again. It does not start a stage before
that stage's existing clock time. After every stage is current, a check is a
no-op. A lock conflict returns exit 3 so a later check can try again. Ambiguous
artifacts return exit 4 and do not run ``--all``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Callable

from aion.recovery.lock import (
    ExclusiveFileLock,
    LockError,
    LockReentryError,
    coordinator_lock_path,
    pipeline_lock_path,
)
from aion.recovery.probe import ProbeFn, ProbeResult, ProbeRules, evaluate
from aion.recovery.run import CommandRejected, run_commands, stage_commands
from aion.recovery.state import (
    STAGES,
    Decision,
    classify_stage,
    recovery_log_path,
    stage_log_path,
)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_LOCK = 3
EXIT_CLOSED = 4

DUE_AT: dict[str, time] = {
    "basic": time(2, 30),
    "standard": time(3, 30),
    "report": time(4, 0),
    "registration": time(4, 15),
}

DEFAULT_INTERVAL_SECONDS = 300
DEFAULT_MAX_CHECKS = 48

Runner = Callable[[list[list[str]]], int]


@dataclass
class Clock:
    """Local naive clock. Tests replace ``now`` and ``sleep``."""

    def now(self) -> datetime:
        return datetime.now().replace(microsecond=0)

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            import time as time_mod

            time_mod.sleep(seconds)


@dataclass
class Outcome:
    code: int
    action: str
    stage: str | None = None
    reason: str = ""
    ran: tuple[str, ...] = ()
    commands: tuple[tuple[str, ...], ...] = ()


@dataclass
class RecoveryEnv:
    repo: Path
    root: Path
    clock: Clock
    rules: ProbeRules
    probe: ProbeFn
    runner: Runner | None = None
    day: str = ""
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS
    max_checks: int = DEFAULT_MAX_CHECKS
    _ran: list[str] = field(default_factory=list)
    _commands: list[tuple[str, ...]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.repo = Path(self.repo)
        self.root = Path(self.root)
        if not self.day:
            self.day = self.clock.now().date().isoformat()
        if self.runner is None:
            repo = self.repo
            self.runner = lambda commands: run_commands(commands, repo=repo)


def run_check(env: RecoveryEnv) -> Outcome:
    """One orchestration. A second coordinator exits 3 without a stage start."""
    env.day = env.clock.now().date().isoformat()
    lock = ExclusiveFileLock(coordinator_lock_path(env.repo))
    token, failed = _acquire(lock)
    if failed is not None:
        _log(env, f"action=stop reason=lock_error winerror={failed.winerror}")
        return Outcome(EXIT_CLOSED, "stop", reason="lock_error")
    if token is None:
        _log(env, f"skip=lock reason=coordinator_busy day={env.day}")
        return Outcome(EXIT_LOCK, "lock", reason="coordinator_busy")
    try:
        return _check_body(env)
    finally:
        token.release()


def run_watch(env: RecoveryEnv) -> Outcome:
    """Bounded re-reads. The coordinator lock is held for the whole loop."""
    started = env.clock.now()
    env.day = started.date().isoformat()
    lock = ExclusiveFileLock(coordinator_lock_path(env.repo))
    token, failed = _acquire(lock)
    if failed is not None:
        _log(env, f"action=stop reason=lock_error winerror={failed.winerror}")
        return Outcome(EXIT_CLOSED, "stop", reason="lock_error")
    if token is None:
        _log(env, f"skip=lock reason=coordinator_busy day={env.day}")
        return Outcome(EXIT_LOCK, "lock", reason="coordinator_busy")
    try:
        last = Outcome(EXIT_OK, "noop", reason="complete")
        for _ in range(env.max_checks):
            if env.clock.now().date().isoformat() != env.day:
                _log(env, f"action=stop reason=date_changed day={env.day}")
                return Outcome(
                    EXIT_CLOSED,
                    "stop",
                    reason="date_changed",
                    ran=tuple(env._ran),
                    commands=tuple(env._commands),
                )
            last = _check_body(env)
            if last.action in ("noop", "stop"):
                return last
            if last.action == "wait":
                env.clock.sleep(_wait_seconds(env, last.stage))
                continue
            if last.code == EXIT_LOCK:
                env.clock.sleep(env.interval_seconds)
                continue
        if last.code == EXIT_LOCK:
            last.reason = "retries_exhausted"
            _log(env, "action=stop reason=retries_exhausted")
        return last
    finally:
        token.release()


def _check_body(env: RecoveryEnv) -> Outcome:
    _log(env, f"recovery check day={env.day}")
    if env.clock.now().date().isoformat() != env.day:
        _log(env, f"action=stop reason=date_changed day={env.day}")
        return _closed(env, "date_changed", None)
    probed = False
    while True:
        if env.clock.now().date().isoformat() != env.day:
            _log(env, f"action=stop reason=date_changed day={env.day}")
            return _closed(env, "date_changed", None)
        action, stage, reason = _next_action(env)
        if action == "noop":
            _log(env, "action=noop reason=complete")
            return Outcome(
                EXIT_OK,
                "noop",
                reason="complete",
                ran=tuple(env._ran),
                commands=tuple(env._commands),
            )
        if action == "stop":
            _log(env, f"action=stop stage={stage} reason={reason}")
            return _closed(env, reason, stage)
        if action == "wait":
            due = DUE_AT[stage or "basic"].strftime("%H:%M")
            _log(env, f"action=wait stage={stage} until={due}")
            return Outcome(
                EXIT_OK,
                "wait",
                stage=stage,
                reason="not_due",
                ran=tuple(env._ran),
                commands=tuple(env._commands),
            )
        if not probed:
            result = _probe(env)
            probed = True
            if not result.ok:
                _log(env, f"action=stop reason={result.reason}")
                return _closed(env, result.reason, stage)
        assert stage is not None
        ran = _execute_stage(env, stage)
        if ran.code == EXIT_LOCK:
            return ran
        if ran.action == "stop":
            return ran
        if not ran.ran or ran.stage not in ran.ran:
            continue


def _next_action(env: RecoveryEnv) -> tuple[str, str | None, str]:
    now = env.clock.now()
    for stage in STAGES:
        decision = classify_stage(env.root, env.day, stage)
        if decision.kind == "complete":
            continue
        if decision.kind in ("ambiguous", "blocked"):
            return "stop", stage, decision.reason
        if now.time() < DUE_AT[stage]:
            return "wait", stage, "not_due"
        return "run", stage, "due"
    return "noop", None, "complete"


def _execute_stage(env: RecoveryEnv, stage: str) -> Outcome:
    """Take the pipeline lock, re-read, then run. Never waits and never re-enters."""
    lock = ExclusiveFileLock(pipeline_lock_path(env.repo))
    if lock.held_by_self:
        raise LockReentryError(stage)
    try:
        token = lock.try_acquire()
    except LockError as exc:
        _log(env, f"action=stop stage={stage} reason=lock_error winerror={exc.winerror}")
        return _closed(env, "lock_error", stage)
    if token is None:
        _log(env, f"skip=lock reason=pipeline_busy stage={stage}")
        _append(stage_log_path(env.root, stage, env.day), env, f"skip=lock reason=pipeline_busy stage={stage}")
        return Outcome(
            EXIT_LOCK,
            "lock",
            stage=stage,
            reason="pipeline_busy",
            ran=tuple(env._ran),
            commands=tuple(env._commands),
        )
    try:
        decision = classify_stage(env.root, env.day, stage)
        if decision.kind != "not_started":
            _log(env, f"action=skip stage={stage} reason={decision.reason}")
            return Outcome(
                EXIT_OK,
                "skip",
                stage=stage,
                reason=decision.reason,
                ran=tuple(env._ran),
                commands=tuple(env._commands),
            )
        try:
            commands = stage_commands(env.repo, stage)
        except CommandRejected as exc:
            _log(env, f"action=stop stage={stage} reason=command_rejected:{exc}")
            return _closed(env, "command_rejected", stage)
        _append(stage_log_path(env.root, stage, env.day), env, _start_line(env, stage))
        code = 1
        try:
            assert env.runner is not None
            code = env.runner(commands)
        except Exception as exc:  # noqa: BLE001 — a stage error must not look complete
            _log(env, f"action=stop stage={stage} reason=runner_error:{exc.__class__.__name__}")
            code = 1
            return _closed(env, "runner_error", stage)
        finally:
            _append(stage_log_path(env.root, stage, env.day), env, f"exit={code}")
        for argv in commands:
            env._commands.append(tuple(argv))
        env._ran.append(stage)
        _log(env, f"action=ran stage={stage} exit={code}")
        fresh = classify_stage(env.root, env.day, stage)
        if fresh.kind != "complete":
            _log(env, f"action=stop stage={stage} reason=not_complete_after_run:{fresh.reason}")
            return _closed(env, f"not_complete_after_run:{fresh.reason}", stage)
        return Outcome(
            EXIT_OK,
            "ran",
            stage=stage,
            reason="complete",
            ran=tuple(env._ran),
            commands=tuple(env._commands),
        )
    finally:
        token.release()


def _probe(env: RecoveryEnv) -> ProbeResult:
    return evaluate(env.rules, env.probe)


def _acquire(lock: ExclusiveFileLock):
    try:
        return lock.try_acquire(), None
    except LockError as exc:
        return None, exc


def _wait_seconds(env: RecoveryEnv, stage: str | None) -> float:
    if stage is None:
        return env.interval_seconds
    now = env.clock.now()
    target = datetime.combine(now.date(), DUE_AT[stage])
    if target <= now:
        return env.interval_seconds
    remaining = (target - now).total_seconds()
    return min(env.interval_seconds, remaining)


def _closed(env: RecoveryEnv, reason: str, stage: str | None) -> Outcome:
    return Outcome(
        EXIT_CLOSED,
        "stop",
        stage=stage,
        reason=reason,
        ran=tuple(env._ran),
        commands=tuple(env._commands),
    )


def _start_line(env: RecoveryEnv, stage: str) -> str:
    import sys

    if stage == "basic":
        detail = "profile=basic --all"
    elif stage == "standard":
        detail = "profile=standard --all"
    elif stage == "report":
        detail = "generate_daily_report --no-markdown"
    else:
        detail = "generate_registration then rebuild_cockpit_index"
    return f"start python={sys.executable} cwd={env.repo} {detail}"


def _log(env: RecoveryEnv, message: str) -> None:
    _append(recovery_log_path(env.root, env.day), env, message)


def _append(path: Path, env: RecoveryEnv, message: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = env.clock.now().strftime("%Y-%m-%d %H:%M:%S")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{stamp}] {message}\n")


def due_map() -> dict[str, str]:
    return {stage: DUE_AT[stage].strftime("%H:%M") for stage in STAGES}


def describe_decision(decision: Decision) -> str:
    return f"{decision.kind}:{decision.reason}"
