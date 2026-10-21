# Monitoring

Active contributors: LanPZ, Lan-io

## Purpose

This page says how to tell whether the nightly batch worked. There is no metrics system, no tracing and no alerting. No SNMP poller, no Zabbix, no push notification. AI-OM-Platform is a batch system watched through log files, Task Scheduler results and the artifacts each run leaves on disk. Someone has to look. The cockpit is a read-only look at yesterday, not a live view.

Related pages: [features/scheduling.md](features/scheduling.md), [features/daily-inspection-workflow.md](features/daily-inspection-workflow.md), [features/licensing-and-data-root.md](features/licensing-and-data-root.md), [how-to-contribute/debugging.md](how-to-contribute/debugging.md), [deployment.md](deployment.md), [background/pitfalls.md](background/pitfalls.md).

## Where logs live

Every wrapper writes one file per day in the data root's `logs/` directory. When no data root is configured, that is the repo root's `logs/`. The directory is gitignored.

| Task | Log file |
| --- | --- |
| `AI-OM-basic-daily` | `logs/basic-all-YYYY-MM-DD.log` |
| `AI-OM-standard-daily` | `logs/standard-all-YYYY-MM-DD.log` |
| `AI-OM-report-daily` | `logs/report-daily-YYYY-MM-DD.log` |
| `AI-OM-registration-daily` | `logs/registration-YYYY-MM-DD.log` (registration and rebuild, or a skip line) |
| `AI-OM-cleanup-weekly` | `logs/cleanup-YYYY-MM-DD.log` |
| Cockpit (manual) | `logs/cockpit-api-YYYY-MM-DD.log` |
| Recovery check (manual, not registered) | `logs/recovery-YYYY-MM-DD.log` (coordinator) and `logs/recovery-{stage}-YYYY-MM-DD.log` (stage output) |
| Pipeline lock skips (program root, not the data root) | `temp/recovery/pipeline-skips.log` |

What a log looks like:

- First line: `[YYYY-MM-DD HH:MM:SS] start python=... cwd=... <what ran>`.
- Body: Python output. The wrappers call `python -u`, so output is unbuffered and you can read a run while it is still going.
- Last line: `[YYYY-MM-DD HH:MM:SS] exit=<code>`.
- A start line with no body and no `exit=` means the wrapper broke before Python finished. The runbooks say to check first whether Windows PowerShell 5.1 turned Python's stderr into a terminating error. The wrappers now run the Python call with `ErrorActionPreference` set to Continue and exit with Python's own exit code.
- `[error]` lines come from the scripts for config and license problems. If `license.required` is true and `config/license.json` is missing, bad or expired, the collect, report, registration and cockpit scripts exit 2 with an `[error]` line. Cleanup does not check the license. See [features/licensing-and-data-root.md](features/licensing-and-data-root.md).

Exit codes:

| Task | 0 | 1 | 2 |
| --- | --- | --- | --- |
| basic / standard (`collect.py`) | all devices succeeded | at least one device failed | bad arguments, bad inventory, or `--date` not today |
| report | formal files written | wrapper could not get an exit code | bad arguments, or the day's `data/` does not exist |
| registration | done | failure (rebuild still runs) | bad config (rebuild is skipped) |
| cleanup | done (also dry-run) | no exit code available | bad `--date-ref` or retention value |

Task Scheduler's `LastTaskResult` matches the wrapper's exit code. The four daily wrappers can also end in `3` (pipeline
lock busy; the stage was skipped before its `start` line, recorded in `temp/recovery/pipeline-skips.log`) or `4` (the
lock file could not be opened). A `3` is retryable, not a failure of the stage itself.

## Morning check

Do this in order. It takes a few minutes.

1. In Task Scheduler (or PowerShell), read the last result for each task:

   ```powershell
   "AI-OM-basic-daily","AI-OM-standard-daily","AI-OM-report-daily","AI-OM-registration-daily" |
     ForEach-Object { Get-ScheduledTaskInfo -TaskName $_ | Select-Object TaskName, LastRunTime, LastTaskResult, NumberOfMissedRuns }
   ```

   Each `LastRunTime` should be today at about 02:30, 03:30, 04:00 and 04:15. `LastTaskResult` should be 0. A basic or standard result of 1 means at least one device failed. It is not a scheduler fault.
2. Check that the day's files exist:
   - `data/YYYY-MM-DD/summary_basic.json` and `summary_standard.json`. Read `eligible`, `attempted`, `succeeded`, `failed`, `skipped`.
   - `reports/YYYY-MM-DD/analysis.json` and `daily_inspection.html`.
   - `reports/YYYY-MM-DD/registration.xlsx`.
3. Open the day's log for any task that is not 0 and read the `start` and `exit=` lines.
4. If you want the cockpit, start it by hand (see [deployment.md](deployment.md)) and check that the overview page loads and the day is not "no inspection data". A day with only the Basic tree and no Standard summary shows as `not_run`, not healthy.

`NumberOfMissedRuns` above zero means Windows missed a trigger. Treat that as a reason to look at the chain, not as a sign it ran.

## Reading a failed batch

In a healthy natural run, each wrapper log holds one start line and one exit line.

| Task | Start | End | Exit |
| --- | --- | --- | --- |
| Basic | 02:30:01 | 02:39:05 | 1 |
| Standard | 03:30:01 | 03:33:22 | 0 |
| Report | 04:00:01 | 04:00:03 | 0 |
| Registration | 04:15:01 | 04:15:02 | 0 |

How to read it:

- The order held and nothing overlapped. Standard started at 03:30:01, well after Basic ended at 02:39:05.
- Basic exit 1 meant 21 of 22 devices succeeded. `data/2026-10-14/summary_basic.json` has `success=false`. Look for `devices[].status=fail` and the `message`, then `data/2026-10-14/<device-id>/meta_basic.json`.
- The failed device was dev-05. Its required command `show running-config` hit an idle timeout after 300 seconds with 11896 bytes buffered. The same command had timed out on 2026-10-13. Basic on 2026-10-15 succeeded for all 22 devices, and the cause was not identified.
- dev-05 is tagged `critical`, so the report carried a P0 `collect_fail` and a P1 `backup_missing`, and the cockpit showed `collect_failed`. That is the existing risk rule working as designed. Do not change the required flag to make the run look clean.
- Standard succeeded for all 22, so a single device failure does not stop the later steps.

A different kind of failure is a run that never happens. On 2026-10-15 Basic finished at 02:34:06 with exit 0. Windows Update rebooted at 02:59 and 03:01. Standard, report and registration did not run and were not caught up by 13:55. The `reports/2026-10-15/` directory did not exist, and the cockpit read model returned `not_run` for that day. Nothing was backfilled. For how to recover, see the "Open scheduler cautions" in [deployment.md](deployment.md) and the off-network section of each schedule runbook: run the four jobs one at a time, never `collect.py --date`.

For debugging a parser or a collection problem once you know the device, see [how-to-contribute/debugging.md](how-to-contribute/debugging.md).

## The daily report as the signal

The report chain is the nearest thing to monitoring the network itself. It reads the files already on disk and produces:

- A health score for the day.
- `risk_total`, the number of devices with risks.
- Risk rows with severity P0 to P3, each naming the host and management address.
- Trend and `consecutive_days` figures for repeat problems.

In the 2026-10-14 validation, health was 18, there were 13 risk rows and `risk_total` was 10 devices. Watch the health trend across days in the cockpit's 14-day matrix. A sudden drop, a new P0, or a risk with a rising `consecutive_days` is the signal to act on. The rules are in `docs/reporting.md` and [features/risk-detection.md](features/risk-detection.md). Analysis details are in [systems/analysis/trends-and-backup.md](systems/analysis/trends-and-backup.md).

## Periodic manual validation

The repo has an acceptance skill for the cockpit at `.agents/skills/verify-cockpit/` (`SKILL.md`). It checks the six acceptance items against `http://127.0.0.1:8766/` using a browser over CDP and HTTP, read-only. It does not use Playwright, does not touch devices and does not change files. When the page, API or sqlite disagrees with the files on disk, the feature is marked FAIL, and the skill does not treat the current page as the standard. Run it after cockpit changes or when a rendered day looks wrong.

## What monitoring is not

- No SNMP, Zabbix or other polling of devices.
- No push alerts by mail, chat or SMS. Nothing tells you a job failed.
- No real-time view. The cockpit is a read-only retrospective of the last collection, and the server only binds `127.0.0.1`.
- No health endpoint, metrics export or tracing.
- The wrappers take a pipeline lock, but nothing alerts on a skipped stage. A lock skip shows up only in `temp/recovery/pipeline-skips.log`, the stage log, and `NumberOfMissedRuns`.
- No models at runtime. Nothing here calls an LLM.

## Key source files

| Path | Role |
| --- | --- |
| `scripts/run_basic_all.ps1` | Basic wrapper, writes `basic-all-*.log` |
| `scripts/run_standard_all.ps1` | Standard wrapper, writes `standard-all-*.log` |
| `scripts/run_report_daily.ps1` | Report wrapper, writes `report-daily-*.log` |
| `scripts/run_registration_daily.ps1` | Registration and rebuild wrapper |
| `scripts/run_cockpit_api.ps1` | Manual cockpit launcher |
| `scripts/recovery_check.py`, `scripts/run_recovery_check.ps1` | Recovery coordinator (not registered) |
| `scripts/_pipeline_lock.ps1` | Shared pipeline lock; skip lines land in `temp/recovery/pipeline-skips.log` |
| `docs/ops-windows-recovery.md` | Recovery runbook |
| `docs/ops-windows-basic-schedule.md` | Failure table for the collect tasks |
| `docs/ops-windows-report-schedule.md` | Report exit codes and troubleshooting |
| `docs/reporting.md` | Health score and risk rules |
| `.agents/skills/verify-cockpit/SKILL.md` | Cockpit acceptance skill |
| `PROGRESS.md` | Current status and open caveats |
