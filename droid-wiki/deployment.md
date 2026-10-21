# Deployment

Active contributors: LanPZ, Lan-io

## Purpose

This page explains how AI-OM-Platform is put on a machine and kept running. There is no CI/CD deployment pipeline, no container image and no server fleet. "Deployed" means one Windows box where a git checkout, a Python virtual environment, a device inventory, SSH keys and five Windows Task Scheduler tasks are in place. Collection, the file-based source of truth, the cockpit index and the cockpit web server all live on that one machine. Nothing is pushed to another service.

For what the scheduled jobs do, see [features/scheduling.md](features/scheduling.md) and [features/daily-inspection-workflow.md](features/daily-inspection-workflow.md). For how the data root and license file are resolved, see [features/licensing-and-data-root.md](features/licensing-and-data-root.md).

## Prerequisites

| Item | Requirement |
| --- | --- |
| Machine | A Windows host on the office network. Do not collect when the machine is off the office network. |
| Python | 3.11+ virtual environment at `.venv` in the repo root, with `pip install -r requirements.txt` (paramiko 3.x). No Node, no npm. |
| Repo | A git checkout that includes the committed `frontend/dist/`. |
| Inventory | `docs/device-inventory.json` in the program root. Uncommitted edits on the old machine must be copied over by hand. |
| SSH keys | The read-only account's private keys in the running user's `~/.ssh/`. File names come from the `ssh_key` field in the inventory. Keys never go in scripts or task arguments. |
| Settings | `config/settings.yaml`, written fresh from `config/settings.example.yaml`. It is gitignored. |
| License | Optional. `license.required` defaults to false. If you turn it on, write `config/license.json` in the program root from `config/license.example.json`. |
| Host keys | Checked against `~/.ssh/known_hosts`. The first collection on a new machine appends entries. Never disable the check (see [security.md](security.md)). |

The tasks run as the current logged-in user (Interactive, Limited run level) so they can read that user's `~/.ssh`. "Run whether the user is logged on or not" is not enabled.

## What "deployed" means

- A git checkout at the program root, updated with `git pull`.
- Four daily tasks and one optional weekly task in Task Scheduler.
- Runtime directories (`raw/`, `data/`, `reports/`, `backups/`, `logs/`) next to the checkout, or in a separate data root.
- A cockpit server that a person starts by hand when they want it.

There is no release step beyond `git pull`. The wrapper scripts find the repo with `$PSScriptRoot`, so no drive letters are written into them. The runtime directories are gitignored. The repository never contains runtime data.

## Registering the scheduled tasks

Each runbook in `docs/` has the exact `Register-ScheduledTask` script. Run them from the repo root. The tasks share one pattern: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <repo>\scripts\<wrapper>.ps1`, start in the repo root, no `.bat` files.

| Task | Trigger | Wrapper | Timeout | Log in data root |
| --- | --- | --- | --- | --- |
| `AI-OM-basic-daily` | Daily 02:30 | `scripts/run_basic_all.ps1` | 3 hours | `logs/basic-all-YYYY-MM-DD.log` |
| `AI-OM-standard-daily` | Daily 03:30 | `scripts/run_standard_all.ps1` | 4 hours | `logs/standard-all-YYYY-MM-DD.log` |
| `AI-OM-report-daily` | Daily 04:00 | `scripts/run_report_daily.ps1` (`--no-markdown`) | 30 minutes | `logs/report-daily-YYYY-MM-DD.log` |
| `AI-OM-registration-daily` | Daily 04:15 | `scripts/run_registration_daily.ps1` | 30 minutes | `logs/registration-YYYY-MM-DD.log` |
| `AI-OM-cleanup-weekly` (optional) | Sunday 05:00 | `scripts/run_cleanup.ps1` | 30 minutes | `logs/cleanup-YYYY-MM-DD.log` |

Runbooks: `docs/ops-windows-basic-schedule.md`, `docs/ops-windows-standard-schedule.md`, `docs/ops-windows-report-schedule.md`, `docs/ops-windows-registration-schedule.md`, `docs/ops-windows-cleanup-schedule.md`.

Notes from those runbooks:

- The registration wrapper runs `scripts/generate_registration.py`, then `scripts/rebuild_cockpit_index.py` for today. Rebuild is a step inside this task. It is not a fifth job and it does not start port 8766.
- Register the report, registration and cleanup tasks by reusing the `Principal` of an existing daily task. On a WORKGROUP machine `USERDOMAIN\USERNAME` can fail to map to a SID.
- The collect wrappers never pass `--date`. A past or future date exits with code 2 before any device is contacted. Re-render an old report with `scripts/generate_daily_report.py --date`.
- Do not change the task names or trigger times. Do not add a fifth daily task.
- To check a fresh registration, run `Start-ScheduledTask -TaskName "<name>"` and then `Get-ScheduledTaskInfo -TaskName "<name>"`. Check the day's `data/YYYY-MM-DD/summary_basic.json` or `summary_standard.json` for collect tasks, or `reports/YYYY-MM-DD/` for report tasks.
- Cleanup keeps raw 30 days, data 90, backups 180, logs 90, reports 365 by default (`retention:` in `config/settings.example.yaml`). It never deletes the reference day. Run `scripts/cleanup_old_data.py --dry-run` first. See [features/data-retention.md](features/data-retention.md).

### StartWhenAvailable

The registration snippets pass `-StartWhenAvailable`. On 2026-10-15 the four daily tasks had
`StartWhenAvailable=True`. The 2026-10-19 read-only preflight still saw the flag set, with an empty
end boundary and an empty repetition interval.

The flag is not ordered catch-up. After the 2026-10-15 reboot, standard, report, and registration
stayed missed (`NumberOfMissedRuns=1` at 16:46, and still at 2026-10-16 00:23). The Task Scheduler
operational log was disabled, so no event states why the engine left them queued. Do not treat the
empty end boundary as a proven cause. Do not add an end boundary to release the four tasks together.

Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 ran jobs together and left the report
or the index out of order. Those starts predate the pipeline lock. The four wrappers now take
`temp/recovery/pipeline.lock` before `start`. A busy lock exits 3 and skips that stage. A skip is
not a queue and is not serial recovery.

The schedule notes state this boundary. They are not approval to register a recovery task, edit
Task Scheduler, recollect by hand, or backfill 2026-10-15.

The recovery coordinator code is on main and is not registered. `config/recovery.yaml` is not
present and is not approved. There is no approved office-network probe anchor. See
[Missed-window recovery](systems/recovery.md) and `docs/ops-windows-recovery.md`.

## Starting the cockpit

The cockpit is not a scheduled task. Do not register it. A person starts it when needed:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run_cockpit_api.ps1
```

The wrapper rebuilds today's index, then runs `scripts/serve_cockpit_api.py`. Keep the window open. You should see `[ok] cockpit http://127.0.0.1:8766`. Open only `http://127.0.0.1:8766/`. The server binds `127.0.0.1` and has no `--host` option. Stop it with `Ctrl+C`. Its log is `logs/cockpit-api-YYYY-MM-DD.log` in the data root. See `docs/ops-windows-cockpit.md` and [features/cockpit-workbench.md](features/cockpit-workbench.md).

## First run on a machine with history

A bare `rebuild_cockpit_index.py` writes only today. If `data/` already holds several days, run this once from the program root before starting the cockpit:

```text
python scripts/rebuild_cockpit_index.py --all-days
```

Without it the 14-day matrix shows only today. After that, the 04:15 task refreshes today each night and the cockpit wrapper's bare rebuild does not delete older days. See [systems/cockpit/sqlite-index.md](systems/cockpit/sqlite-index.md).

## Machine migration

The runbook is `docs/ops-windows-migrate.md`. The procedure does not need Node and does not run `collect.py --all`.

| Moves | Regenerated or rewritten | Stays per machine |
| --- | --- | --- |
| Git repo (with `frontend/dist/`) | `.venv` (copy it, or rebuild and reinstall) | `~/.ssh` private keys, placed by hand |
| `docs/device-inventory.json` (if edited and uncommitted) | `config/settings.yaml` from the example | `config/license.json`, written in the program root if needed |
| `data/`, `reports/`, `raw/`, `backups/` | `data/cockpit.sqlite` via `--all-days` | `known_hosts` entries (TOFU on first collection) |
| `logs/` (only if you want the history) | The five scheduled tasks, registered again | |

Never move `config/settings.yaml`, `config/license.json`, SSH keys, `data/cockpit.sqlite` or `node_modules`. The old settings file can hold old drive paths.

Steps on the new machine:

1. Put the repo in place, restore or rebuild `.venv`, write `config/settings.yaml`, place the keys.
2. Copy the runtime directories into the repo root (or into the data root, if split). Copy all of them, not just `data/`.
3. Register the four daily tasks (and the weekly cleanup if you use it) from the runbooks.
4. Run `python scripts/rebuild_cockpit_index.py --all-days`.
5. Start the cockpit by hand and open `http://127.0.0.1:8766/`.

It worked when the page loads (not `frontend_missing`), the 14-day matrix shows the copied days, and no `node.exe` runs.

## Data root split

By default the program root and the data root are the same directory. To split them, set one of these:

1. Environment variable `AION_DATA_ROOT` (non-empty), or
2. `paths.data_root` in `config/settings.yaml`.

`resolve_data_root` in `src/aion/config.py` applies that order, and falls back to the program root. Relative values expand from the program root. The data root holds `raw/`, `data/`, `reports/`, `backups/`, `logs/` and `data/cockpit.sqlite`. Code, `frontend/dist`, the inventory, `config/`, `.venv` and the wrappers stay in the program root. Set only one of the two options so they cannot disagree. The license file stays in the program root, not the data root. Nothing migrates data automatically: copy the whole tree by hand. Details are in [features/licensing-and-data-root.md](features/licensing-and-data-root.md).

## Backup expectations

The git repository does not contain `raw/`, `data/`, `logs/`, `backups/` or `reports/`. They exist only on the machine. The repository has no tooling that backs them up. If you need a copy, back up the runtime directories and the key files yourself. A lost data root cannot be rebuilt from git. The cockpit index is derived and can always be rebuilt from `data/` and `reports/`.

## Open scheduler cautions

These come from the schedule notes and `PROGRESS.md`. The missed window is not fixed.

- `StartWhenAvailable` is set. It is not ordered catch-up. The runbooks do not say the four tasks
  start together after a wake.
- The four wrappers take `temp/recovery/pipeline.lock` before `start`. A conflict exits 3 and skips
  that stage. The skip does not run the stage later. The recovery coordinator that would walk the
  stages in order is not registered.
- On 2026-10-15 Basic finished at 02:34:06. Windows Update then rebooted the machine at 02:59 and
  03:01. Standard, report and registration were missed and still had not run by 13:55. At 16:46,
  and again at 2026-10-16 00:23, each of the three still showed `NumberOfMissedRuns=1`. The
  operational log was disabled, so it does not state an engine reason.
- Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 overlapped. Those starts predate
  the pipeline lock.
- Do not add an `EndBoundary` to force a release. Do not start the four jobs in the same second.
- `config/recovery.yaml` is not created. These notes are not approval to register recovery, edit
  the scheduler, recollect, or backfill 2026-10-15.

See [background/pitfalls.md](background/pitfalls.md) and [how-to-monitor.md](how-to-monitor.md).

## Key source files

| Path | Role |
| --- | --- |
| `docs/ops-windows-migrate.md` | Machine migration runbook |
| `docs/ops-windows-basic-schedule.md` | Basic task registration and troubleshooting |
| `docs/ops-windows-standard-schedule.md` | Standard task registration |
| `docs/ops-windows-report-schedule.md` | Report task registration |
| `docs/ops-windows-registration-schedule.md` | Registration task, ends with index rebuild |
| `docs/ops-windows-cleanup-schedule.md` | Weekly retention cleanup |
| `docs/ops-windows-cockpit.md` | Manual cockpit start |
| `docs/ops-windows-recovery.md` | Missed-window recovery runbook (coordinator not registered) |
| `docs/conventions.md` | Directory layout, program root vs data root |
| `scripts/run_basic_all.ps1` | Basic wrapper |
| `scripts/run_standard_all.ps1` | Standard wrapper |
| `scripts/run_report_daily.ps1` | Report wrapper |
| `scripts/run_registration_daily.ps1` | Registration plus rebuild wrapper |
| `scripts/run_cleanup.ps1` | Cleanup wrapper |
| `scripts/run_cockpit_api.ps1` | Manual cockpit launcher |
| `scripts/_pipeline_lock.ps1` | Shared pipeline lock for the four daily wrappers |
| `scripts/recovery_check.py`, `scripts/run_recovery_check.ps1` | Recovery coordinator CLI and wrapper (not registered) |
| `scripts/rebuild_cockpit_index.py` | Index rebuild (`--all-days`) |
| `src/aion/config.py` | `resolve_data_root` |
| `config/settings.example.yaml` | Settings template, retention defaults |
