# Monitoring

AI-OM-Platform has no metrics, tracing, alerting, SNMP polling or health endpoint. It is a batch system checked through Task Scheduler results, wrapper logs and the artifacts each stage leaves on disk. Someone has to look. The cockpit is a read-only look at the last collection, not a live view.

## Logs

One file per run, in the data root `logs/` (the repo root when no data root is set):

| Source | Log |
| --- | --- |
| basic / standard | `basic-all-YYYY-MM-DD.log`, `standard-all-YYYY-MM-DD.log` |
| report | `report-daily-YYYY-MM-DD.log` |
| registration + index rebuild | `registration-YYYY-MM-DD.log` |
| cleanup | `cleanup-YYYY-MM-DD.log` |
| cockpit (manual) | `cockpit-api-YYYY-MM-DD.log` |
| recovery check (manual, not registered) | `recovery-YYYY-MM-DD.log`, `recovery-<stage>-YYYY-MM-DD.log` |
| pipeline lock skips | `temp/recovery/pipeline-skips.log` (program root) |

A healthy log has a `[time] start python=… cwd=…` line, unbuffered Python output, and a `[time] exit=<code>` line. `[error]` lines mark config or license failures. `start` with no body and no `exit=` means the wrapper broke before Python finished.

## Exit codes

`LastTaskResult` equals the wrapper's exit code.

| Code | basic / standard | report | registration | cleanup |
| --- | --- | --- | --- | --- |
| 0 | every device ok | formal files written | done | done (incl. dry run) |
| 1 | at least one device failed | no exit code available | failed, index still rebuilt | no exit code available |
| 2 | bad args, inventory, settings, license, or `--date` ≠ today | bad args, or no `data/<day>/` | bad config, rebuild skipped | bad `--date-ref` or retention |
| 3 | pipeline lock busy: stage skipped before `start` (retryable) | same | same | — |
| 4 | lock file could not be opened | same | same | — |

## Morning check

1. Task results:

   ```powershell
   "AI-OM-basic-daily","AI-OM-standard-daily","AI-OM-report-daily","AI-OM-registration-daily" |
     ForEach-Object { Get-ScheduledTaskInfo -TaskName $_ |
       Select-Object TaskName, LastRunTime, LastTaskResult, NumberOfMissedRuns }
   ```

   Each `LastRunTime` should be today near 02:30, 03:30, 04:00, 04:15. A collect result of 1 means a device failed, not a scheduler fault. `NumberOfMissedRuns > 0` means Windows missed a trigger: check the chain, do not assume it ran.
2. Artifacts exist: `data/<day>/summary_basic.json` and `summary_standard.json` (read `eligible`, `attempted`, `succeeded`, `failed`, `skipped`), `reports/<day>/analysis.json`, `daily_inspection.html`, `registration.xlsx`.
3. For any non-zero task, open its log and read `start` / `exit=`.
4. Optionally start the cockpit and confirm the day is not `no_data`. A day with basic but no standard summary shows `not_run`, not healthy.

## Reading a failed device

`summary_<profile>.json` → the `devices[]` row with `status=fail` and its `message` → `data/<day>/<id>/meta_<profile>.json` → the command with `ok=false` → its file in `raw/<day>/<id>/`. A required command that failed on a core or critical device produces a P0 `collect_fail` (and, for basic, a `backup_missing`) in the report. That is the rule working; do not relax `required` to make a run look clean. Diagnosis steps: [Debugging](how-to-contribute/debugging.md).

## The report as the network signal

The daily report is the closest thing to network monitoring: health score, risk rows (P0–P3, each naming host and management IP), and `consecutive_days` for repeat problems. Watch the trend in the cockpit timeline (status matrix and health series): a sudden score drop, a new P0, or a rising `consecutive_days` is the signal to act on. Rules: [Risk detection](features/risk-detection.md).

## Periodic validation

The live cockpit is checked by hand: open `http://127.0.0.1:8766/`, compare the selected day with `reports/<date>/analysis.json`, and call `GET /api/days` and `GET /api/fleet?date=...` directly. When the page, API or index disagrees with the files on disk, the files win; the current page is never treated as the standard. (The `verify-cockpit` skill covered the first workbench and was removed in LAN-155.)

## Not provided

No push alerts (mail, chat, SMS), no alert on a lock skip, no remote dashboard, no runtime model.
