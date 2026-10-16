#!/usr/bin/env python3
"""Recovery check for the local business day. Does not register Task Scheduler.

One process re-reads today's artifacts and runs the next due stage, or
``--watch`` repeats that check on a bounded interval. There is no historical
date override and no all-days switch. An unapproved office-network probe
refuses before any stage.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from aion.config import PROJECT_ROOT, resolve_data_root  # noqa: E402
from aion.recovery.coordinator import (  # noqa: E402
    DEFAULT_INTERVAL_SECONDS,
    DEFAULT_MAX_CHECKS,
    EXIT_USAGE,
    Clock,
    RecoveryEnv,
    run_check,
    run_watch,
)
from aion.recovery.probe import load_rules, tcp_probe  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="recovery_check")
    parser.add_argument(
        "--watch",
        action="store_true",
        help="re-read today's artifacts on a bounded interval",
    )
    parser.add_argument("--root", type=Path, help="data root (default: resolved data root)")
    parser.add_argument("--repo", type=Path, help="program root (default: this repo)")
    parser.add_argument("--config", type=Path, help="probe rules (default: config/recovery.yaml)")
    parser.add_argument("--interval-seconds", type=float, default=DEFAULT_INTERVAL_SECONDS)
    parser.add_argument("--max-checks", type=int, default=DEFAULT_MAX_CHECKS)
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if isinstance(code, int) and not isinstance(code, bool):
            return code
        return EXIT_USAGE
    if args.interval_seconds <= 0 or args.max_checks < 1:
        print("interval-seconds must be > 0 and max-checks must be >= 1", file=sys.stderr)
        return EXIT_USAGE
    repo = Path(args.repo) if args.repo is not None else PROJECT_ROOT
    root = Path(args.root) if args.root is not None else resolve_data_root()
    config = Path(args.config) if args.config is not None else repo / "config" / "recovery.yaml"
    env = RecoveryEnv(
        repo=repo,
        root=root,
        clock=Clock(),
        rules=load_rules(config),
        probe=tcp_probe,
        interval_seconds=args.interval_seconds,
        max_checks=args.max_checks,
    )
    outcome = run_watch(env) if args.watch else run_check(env)
    print(
        f"recovery action={outcome.action} code={outcome.code} "
        f"stage={outcome.stage or '-'} reason={outcome.reason}"
    )
    return outcome.code


if __name__ == "__main__":
    sys.exit(main())
