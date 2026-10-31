# Daily inspection workflow

## Purpose

Every night the collector inspects the inventory read-only, writes the results to disk, and derives a report, a register and a cockpit index from those files. In the morning the operator reads finished artifacts. No step calls a model or pushes data anywhere.

## The chain

| Task (Task Scheduler) | Trigger | Wrapper | Runs | Time limit | Log in data root `logs/` |
| --- | --- | --- | --- | --- | --- |
| `AI-OM-basic-daily` | daily 02:30 | `scripts/run_basic_all.ps1` | `collect.py --profile basic --all` | 3 h | `basic-all-YYYY-MM-DD.log` |
| `AI-OM-standard-daily` | daily 03:30 | `scripts/run_standard_all.ps1` | `collect.py --profile standard --all` | 4 h | `standard-all-YYYY-MM-DD.log` |
| `AI-OM-report-daily` | daily 04:00 | `scripts/run_report_daily.ps1` | `generate_daily_report.py --no-markdown` | 30 min | `report-daily-YYYY-MM-DD.log` |
| `AI-OM-registration-daily` | daily 04:15 | `scripts/run_registration_daily.ps1` | `generate_registration.py`, then `rebuild_cockpit_index.py` | 30 min | `registration-YYYY-MM-DD.log` |
| `AI-OM-cleanup-weekly` (optional) | Sunday 05:00 | `scripts/run_cleanup.ps1` | `cleanup_old_data.py` | 30 min | `cleanup-YYYY-MM-DD.log` |

```mermaid
flowchart LR
    A["02:30 basic"] --> B["03:30 standard"] --> C["04:00 report"] --> D["04:15 registration"] --> E["index rebuild"]
    A -. "raw/ data/ backups/" .-> FS[("data root")]
    B -. "raw/ data/" .-> FS
    C -. "analysis.json, html" .-> FS
    D -. "registration.xlsx" .-> FS
    E -. "cockpit.sqlite" .-> FS
```

Each stage needs the previous one: the report exits 2 if `data/YYYY-MM-DD/` does not exist, and registration reads the report's `analysis.json`. Registration exit 1 still rebuilds the index; exit 2 (bad config) skips it; the wrapper returns the larger code. The cockpit server is **not** a task; it is started by hand ([Cockpit workbench](cockpit-workbench.md)).

## Wrapper behaviour

All wrappers share one pattern, because Windows PowerShell 5.1 turns native stderr under `2>&1` into a terminating error when `$ErrorActionPreference = "Stop"`:

- Prefer `.venv\Scripts\python.exe`; working directory = program root (from `$PSScriptRoot`); logs go to the data root.
- Run `python -u` with error action `Continue` for that call only; append with `Add-Content -Encoding utf8` (5.1 `Tee-Object` writes UTF-16).
- Write a `start` header and an `exit=<code>` footer; return Python's exit code (1 if Python or the script is missing).
- The four daily wrappers first take `temp/recovery/pipeline.lock` through `scripts/_pipeline_lock.ps1`. Busy → exit 3, an open error → exit 4, both **before** the `start` line, with a `skip=lock` line in `temp/recovery/pipeline-skips.log`.

A log with `start` but no body and no `exit=` points at the stderr problem above.

## Today-only collection

Collection writes only the collector's local today. A `--date` that is not today exits 2 before any connection. To rebuild a past report from data already on disk, use `generate_daily_report.py --date YYYY-MM-DD`; never re-collect into a past date.

## What the operator reads

- `reports/YYYY-MM-DD/daily_inspection.html` — formal report ([Report](../systems/report.md)).
- `reports/YYYY-MM-DD/registration.xlsx` — asset register ([Registration](../systems/registration.md)).
- The cockpit, for the same day plus a 14–90 day timeline.

How failures show up:

| Situation | Shown as |
| --- | --- |
| Device failed collection | `collect_fail` risk (P0 if core/critical, else P1); cockpit `collect_failed` |
| Profile has per-device meta but no summary (interrupted batch) | "batch incomplete", source `meta` — not "not collected" |
| Profile has neither | "not collected", counts empty |
| Optional command failed | `command_failed` parse warning (解析提示), no deduction |

## Scheduling caveats (open)

These stand until an owner decision changes them; `PROGRESS.md` § 3 is authoritative.

- `StartWhenAvailable` is set on the four daily tasks. It is **not** ordered catch-up: after a missed window Windows may start several stages together or not at all.
- The pipeline lock turns overlaps into skips (exit 3). A skip is not a queue and is not re-run.
- The serial recovery coordinator is on `main` but not registered, and `config/recovery.yaml` does not exist ([Missed-window recovery](../systems/recovery.md)).
- Do not add an `EndBoundary`, do not start the tasks in the same second, do not collect off the office network, and do not backfill a past date.
- A same-day manual rerun overwrites that day's `raw/`, `data/`, `reports/`, `backups/`. Copy and hash first.

## Entry points for modification

- What is collected: `src/aion/profiles/` (basic is frozen; see `docs/profiles.md`).
- Report content and risk rules: `src/aion/analysis/`, `src/aion/report/`, `docs/reporting.md`.
- Task names, times, limits: the runbooks `docs/ops-windows-*-schedule.md`, then re-register on the host. Change all wrappers together; they share one helper block.

## Key source files

| Path | Role |
| --- | --- |
| `scripts/run_{basic_all,standard_all,report_daily,registration_daily,cleanup}.ps1` | Task wrappers |
| `scripts/_pipeline_lock.ps1`, `scripts/_data_root.ps1` | Shared lock and data-root helpers |
| `docs/ops-windows-{basic,standard,report,registration,cleanup}-schedule.md` | Registration scripts and troubleshooting |
| `docs/ops-windows-recovery.md` | Lock and recovery runbook |
