# Missed-window recovery

Active contributors: LanPZ, Lan-io

## Purpose

`src/aion/recovery/` is a serial catch-up coordinator for the four daily stages. When a scheduled window is missed, a check re-reads that local business day's artifacts, runs the next stage that is due and still incomplete, and stops fail-closed on anything ambiguous. The code is on `main` and is not deployed: no Task Scheduler task points at it, and `config/recovery.yaml` does not exist. `StartWhenAvailable` on the four daily tasks is not this coordinator and is not ordered catch-up. The operator runbook, including the not-yet-authorized deployment steps, is `docs/ops-windows-recovery.md`.

## Key abstractions

| Name | File | Role |
| --- | --- | --- |
| `ExclusiveFileLock` | `src/aion/recovery/lock.py` | Non-blocking Windows `CreateFileW` open with no sharing and an inheritable handle. Busy returns `None`; other open errors raise `LockError`. Re-acquiring a lock this process already holds raises `LockReentryError` instead of deadlocking |
| `pipeline_lock_path` / `coordinator_lock_path` | `src/aion/recovery/lock.py` | `temp/recovery/pipeline.lock` (one daily stage at a time) and `temp/recovery/coordinator.lock` (one orchestration at a time), both under the program root |
| `classify_stage` / `Decision` | `src/aion/recovery/state.py` | Judges one stage from its artifacts and wrapper log. Kinds: `complete`, `not_started`, `blocked`, `ambiguous`, each with a reason |
| `parse_wrapper_log` | `src/aion/recovery/state.py` | Reads the wrapper marker log: `start` headers and `exit=` footers. A log that exists but cannot be read is an error, never an empty log |
| `run_check` / `run_watch` | `src/aion/recovery/coordinator.py` | One orchestration, or a bounded re-read loop. Stage due times: basic 02:30, standard 03:30, report 04:00, registration 04:15 |
| `load_rules` / `evaluate` / `tcp_probe` | `src/aion/recovery/probe.py` | Office-network probe. Missing file, `approved` other than true, or empty targets refuse recovery before any stage; the probe function is not called unless the rules are approved |
| `stage_commands` / `run_commands` | `src/aion/recovery/run.py` | The stage argv lists, in-process execution, and the guard that rejects `--date` and all-days switches |
| `recovery_check.py` | `scripts/recovery_check.py` | CLI: one check, or `--watch` with a bounded interval and budget |

## How it works

### Two kernel locks

| Lock file | Who holds it | Scope |
| --- | --- | --- |
| `temp/recovery/pipeline.lock` | The four daily wrappers (whole run), and the coordinator (only while it runs one stage) | One daily stage at a time |
| `temp/recovery/coordinator.lock` | The coordinator, for its whole check or watch loop | One orchestration at a time |

The lock is a kernel exclusive file handle, not a PID file. The kernel releases it when the last handle closes, including when a process dies, so there is no timeout-based stealing. A Python child keeps the lock after the PowerShell parent exits because the handle is inheritable. The sidecar `*.note.json` next to a lock records a PID for diagnosis only; acquisition never reads it. The PowerShell side of the same lock lives in `scripts/_pipeline_lock.ps1`, so a busy conflict is decided before Python starts and before any `start` line is written.

The coordinator runs stage scripts in-process while it holds the pipeline lock. It never starts the wrappers: they take the same lock and would deadlock against it.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Nothing to do: no stage is due yet, or the day is complete. Later checks are no-ops |
| 1 | Not a coordinator verdict. A collection batch that exited 1 with counts consistent in the summary is a complete batch, so the coordinator passes it through |
| 2 | Usage error (bad arguments) |
| 3 | Skipped for a busy lock: `pipeline_busy` or `coordinator_busy`. Also an open `start` whose pipeline lock is held by another process (`stage_running`): the stage is live, a later check retries. Never a stage failure and never completion |
| 4 | Fail-closed: lock open error, local date change (`date_changed`), unapproved or failing probe (`probe_unconfigured`, `probe_config_invalid`, `probe_failed`), ambiguous artifacts (open start with a free lock, second collection start, meta without summary, exit/summary conflict, `log_unreadable`, `duplicate_start`), still incomplete after a repair run (`not_complete_after_run`), watch budget exhausted with stages pending (`checks_exhausted`), or a stage output log that cannot be opened (`stage_log_open_error`) |

### Stage classification

Every check re-reads the day's artifacts from disk; no state is carried between checks. The business day freezes at entry, and is re-validated after the pipeline lock is taken but before any `start` marker or runner: a probe or lock wait that crosses local midnight stops with `date_changed` and runs nothing.

- **Collection (basic, standard).** A summary that agrees with exactly one start/exit pair is complete, including an exit 1 batch whose `failed` count matches (for example 21 of 22 devices). A missing wrapper log with a self-consistent summary is also complete. An open start with the pipeline lock held elsewhere is a live stage (`stage_running`, exit 3). An open start with a free lock, a second collection start, meta without a summary, a summary that disagrees with the log, or an unreadable log is ambiguous: the coordinator stops instead of running `--all` over that day, because a full collection rewrites the day's `raw/` and `data/`.
- **Report.** Considered only after both collections are complete. Complete means `analysis.json` and `daily_inspection.html` exist, both profiles are present and not incomplete, and the generation time is not older than the summaries. Stale artifacts may be repaired once when every earlier start has an exit and there has not been a second start; after the repair the stage is re-classified, and still incomplete stops.
- **Registration.** Considered only after the report is complete. `registration.xlsx` must not be older than `analysis.json`, the day index must show the analysis, html and xlsx columns, and the profile counts must agree with the summaries. One repair, same rules as the report. The stage runs `generate_registration.py` then `rebuild_cockpit_index.py`; a registration exit 2 skips the rebuild.

### Watch mode

`--watch` re-reads on a 300 second interval with a budget of 72 checks (about six hours, enough for a 00:00 start through the 04:15 registration with lock-retry margin). The coordinator lock is held for the whole loop. When the budget runs out, the outcome is never success: a last-check lock conflict stays exit 3 (`retries_exhausted`, a later run can finish the day), while any other pending work is exit 4 (`checks_exhausted`, with `pending_until` logged). Every sleep is followed by a state check, and a local date change stops immediately.

### Stage output logs

A recovery run writes the stage's stdout/stderr to `logs/recovery-{stage}-{day}.log` (`recovery begin` line, stage output, `recovery end` line), keeping raw stage output out of the wrapper marker log that the state machine parses. The coordinator log `logs/recovery-{day}.log` links them with `stage_output` lines. An output log that cannot be opened stops before the run (`stage_log_open_error`, no `start` marker, the stage stays not started). A failure writing the log after the run only records `stage_log_error`; completion is always judged from the artifacts, so a log problem never marks an unfinished stage complete.

## Integration points

- The four daily wrappers take the same pipeline lock through `scripts/_pipeline_lock.ps1` and exit 3 on a busy conflict before their `start` line, appending a `skip=lock` line to `temp/recovery/pipeline-skips.log` and the stage log. See [Scheduling](../features/scheduling.md).
- Stage commands are the same scripts the wrappers run, executed in-process; see [Collection](collection.md), [Report](report.md) and [Registration](registration.md).
- Probe rules come from `config/recovery.yaml` (gitignored); the committed template is `config/recovery.example.yaml` with `approved: false` and no targets. See [Configuration](../reference/configuration.md).
- Wrapper logs and artifact expectations are on [Debugging](../how-to-contribute/debugging.md) and [Monitoring](../how-to-monitor.md).
- Not-registered status and the deployment checklist: [Deployment](../deployment.md) and `docs/ops-windows-recovery.md`.

## Entry points for modification

- A new classification case: `src/aion/recovery/state.py`, and keep it fail-closed. A stage log that exists but cannot be read must stay ambiguous.
- New stage: add the due time to `DUE_AT` and the command list to `stage_commands` in `src/aion/recovery/run.py`. Never add a date or all-days argument.
- Lock behavior: `src/aion/recovery/lock.py` and `scripts/_pipeline_lock.ps1` together. Do not turn the note file into a lock or add PID-based stealing.
- Probe rules: `src/aion/recovery/probe.py`. No host, port or device address is ever named in the repository.
- Regression scope: `tests/test_lan130_recovery.py` (state machine and coordinator) and the wrapper lock test that copies `run_basic_all.ps1` and `_pipeline_lock.ps1` into a temp repo and holds that copy's lock. Never execute source-tree `scripts/run_*.ps1` in a test: a held source-tree lock makes a real daily stage exit 3 and append to the source tree's `temp/recovery/pipeline-skips.log`.

## Key source files

| File | Role |
| --- | --- |
| `src/aion/recovery/coordinator.py` | Orchestration, watch loop, exit codes, stage logging |
| `src/aion/recovery/state.py` | Day-artifact classification and log parsing |
| `src/aion/recovery/lock.py` | Kernel exclusive locks |
| `src/aion/recovery/probe.py` | Approved-target probe rules |
| `src/aion/recovery/run.py` | Stage commands and in-process execution |
| `scripts/recovery_check.py`, `scripts/run_recovery_check.ps1` | CLI and wrapper (not registered) |
| `scripts/_pipeline_lock.ps1` | PowerShell side of the pipeline lock |
| `docs/ops-windows-recovery.md` | Operator runbook and deployment checklist |
