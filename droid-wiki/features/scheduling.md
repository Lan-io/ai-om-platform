# Scheduling and day batches

Active contributors: LanPZ, Lan-io

## Purpose

Windows Task Scheduler runs the nightly chain on the collection machine. Each task calls a PowerShell wrapper that runs one Python script, logs its output, and returns the Python exit code. This page covers the tasks, the wrapper design and the open caveats.

## Key abstractions

| Task name | Trigger | Wrapper | Time limit | Log in `logs/` |
| --- | --- | --- | --- | --- |
| `AI-OM-basic-daily` | Daily 02:30 | `scripts/run_basic_all.ps1` | 3 hours | `basic-all-YYYY-MM-DD.log` |
| `AI-OM-standard-daily` | Daily 03:30 | `scripts/run_standard_all.ps1` | 4 hours | `standard-all-YYYY-MM-DD.log` |
| `AI-OM-report-daily` | Daily 04:00 | `scripts/run_report_daily.ps1` | 30 minutes | `report-daily-YYYY-MM-DD.log` |
| `AI-OM-registration-daily` | Daily 04:15 | `scripts/run_registration_daily.ps1` | 30 minutes | `registration-YYYY-MM-DD.log` |
| `AI-OM-cleanup-weekly` | Sunday 05:00 | `scripts/run_cleanup.ps1` | 30 minutes | `cleanup-YYYY-MM-DD.log` |

The cockpit is not a task. `scripts/run_cockpit_api.ps1` is started by hand, on `127.0.0.1:8766`, only when someone is at the machine. The migration runbook says not to register it and not to add a fifth daily job.

## How it works

**Order matters.** The report needs `data/` from the collection tasks, and registration needs the report. The gaps between start times (one hour, 30 minutes, 15 minutes) are buffers. The report exits with code 2 if `data/YYYY-MM-DD/` does not exist yet.

**Wrapper design.** Windows PowerShell 5.1 treats native stderr inside a `2>&1` pipeline as a terminating `NativeCommandError` when `$ErrorActionPreference = "Stop"`. That used to kill a batch before the summary and the `exit=` line. Each wrapper now:

- sets error action to `Continue` for the Python call only, and turns off `PSNativeCommandUseErrorActionPreference` where present;
- runs `python -u` so progress flushes while the process is alive;
- appends everything with `Add-Content -Encoding utf8` (5.1 `Tee-Object` writes UTF-16);
- writes a `start` header and an `exit=` footer, and exits with the Python code;
- falls back to exit 1 if Python or the script is missing, or the code is unavailable.

The wrapper prefers `.venv\Scripts\python.exe`, changes to the program root from `$PSScriptRoot`, and writes logs to the data root `logs/` (the repo root when no data root is configured). If a log shows `start` but no body, suspect this stderr problem before blaming policy, paths or working directory.

**Registration wrapper.** It runs registration then `scripts/rebuild_cockpit_index.py`. The rebuild is an extra step inside the task, not another task.

### Caveats

These are open. Do not describe the missed window as fixed.

- **Flag, not recovery.** All four daily tasks have `StartWhenAvailable` set. That flag is not
  ordered catch-up. Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 overlapped and
  predate the pipeline lock. Phase 2 found no valid report for 2026-09-25 to 2026-10-08 after
  that period.
- **Lock skips.** The four wrappers take `temp/recovery/pipeline.lock` before `start`. A busy
  lock exits 3 and does not start that stage. The skip is not a queue. The serial recovery
  coordinator is code on main and is not registered; see [Missed-window recovery](../systems/recovery.md).
  `config/recovery.yaml` is not present and is not approved.
- **Missed runs not caught up.** After a Windows Update reboot on 2026-10-15, standard, report,
  and registration still showed `NumberOfMissedRuns=1` at 16:46 and at 2026-10-16 00:23. The
  operational log was disabled, so it does not state an engine reason. Do not treat the empty
  end boundary as a proven cause. Do not add an end boundary. A manual serial run does not prove
  catch-up works, and these notes do not authorize one.
- **Off the office network.** Do not collect when the machine is not on the office network. Do not
  start the four tasks in the same second. Never recollect a past date. Do not backfill
  2026-10-15. See the runbooks and [Pitfalls](../background/pitfalls.md).

### Migration

`docs/ops-windows-migrate.md` lists what to redo on a new machine: write `config/settings.yaml` fresh from the example, put the SSH keys in the user's `~/.ssh/`, and register the four daily tasks. Each runbook has the registration script (`docs/ops-windows-basic-schedule.md`, `docs/ops-windows-standard-schedule.md`, `docs/ops-windows-report-schedule.md`, `docs/ops-windows-registration-schedule.md`, `docs/ops-windows-cleanup-schedule.md`). Tasks run as the current user (Interactive, Limited) so Python can read `~/.ssh`. Never put key paths or passwords in task arguments. The cleanup task reuses the Principal of an existing daily task to avoid account mapping failures on WORKGROUP machines.

## Integration points

- Chain behavior and artifacts: [Daily inspection workflow](daily-inspection-workflow.md).
- Locks and catch-up coordinator: [Missed-window recovery](../systems/recovery.md).
- Collection scripts: [Collection](../systems/collection.md).
- Registration steps: [Deployment](../deployment.md).
- Weekly task detail: [Data retention and cleanup](data-retention.md).

## Entry points for modification

- Task times or limits: change them in the runbook and re-register on the machine. Do not edit the other tasks while adding one.
- Wrapper behavior: all wrappers share the same helper block. Change them together.
- Do not add an end boundary, and do not register the recovery coordinator, without a separate
  operator decision. The pipeline lock is already in the four daily wrappers.

## Key source files

| Path | Role |
| --- | --- |
| `scripts/run_basic_all.ps1` | Basic wrapper. |
| `scripts/run_standard_all.ps1` | Standard wrapper. |
| `scripts/run_report_daily.ps1` | Report wrapper. |
| `scripts/run_registration_daily.ps1` | Registration and index wrapper. |
| `scripts/run_cleanup.ps1` | Weekly cleanup wrapper. |
| `scripts/_pipeline_lock.ps1` | Shared pipeline lock helper for the four daily wrappers. |
| `scripts/recovery_check.py`, `scripts/run_recovery_check.ps1` | Recovery coordinator CLI and wrapper (not registered). |
| `docs/ops-windows-recovery.md` | Recovery runbook and deployment checklist. |
| `scripts/_data_root.ps1` | Resolves the data root for log location. |
| `scripts/run_cockpit_api.ps1` | Manual cockpit launcher. |
| `docs/ops-windows-migrate.md` | Migration steps. |
