# Debugging

Active contributors: LanPZ, Lan-io

## Purpose

When a nightly job or the cockpit misbehaves, the evidence is already on disk. This page lists where to look and in what
order. It does not need a model or a device connection. For ongoing monitoring see [How to monitor](../how-to-monitor.md).
For known traps see [Pitfalls](../background/pitfalls.md).

## Evidence by layer

| Question | Look at |
| --- | --- |
| Did the scheduled job run, and how did it end? | `logs/` under the data root, plus Task Scheduler |
| Was a stage skipped for the pipeline lock? | `temp/recovery/pipeline-skips.log` in the program root, plus the `skip=lock` line in the stage log |
| What did a recovery run do? | `logs/recovery-YYYY-MM-DD.log` (coordinator) and `logs/recovery-{stage}-YYYY-MM-DD.log` (stage output) |
| What did the report see? | `reports/YYYY-MM-DD/analysis.json` |
| Why is one device missing or failed? | `raw/YYYY-MM-DD/<device-id>/` and `data/YYYY-MM-DD/<device-id>/meta_<profile>.json` |
| Why is the cockpit page wrong? | The report chain first (the cockpit index is derived and rebuildable), then the index |

## Wrapper and task logs

The `scripts/run_*.ps1` wrappers (basic, standard, report, registration, cleanup, cockpit API, recovery check) write a log per run under
`logs/` in the data root, for example `report-daily-YYYY-MM-DD.log`. A run has a start header, the Python output and an
`exit=N` footer. Python runs as `python -u` so progress is flushed while the process lives. Python CLIs print failures as
`[error] ...` on stderr, so search the log for `[error]` first. Scheduled task names follow `AI-OM-*`, for example
`AI-OM-basic-daily` and `AI-OM-standard-daily`. Check them with `Get-ScheduledTaskInfo -TaskName ...` (last run time and
last result) and the Task Scheduler history. The per-task setup docs are `docs/ops-windows-*-schedule.md`.

The wrappers return the Python exit code. Non-fatal stderr does not kill the whole batch under
Windows PowerShell 5.1, so a noisy stderr line does not mean the batch died; read the `exit=` footer.

## Exit codes

From `docs/conventions.md`:

- `0`: success (collection: every targeted device succeeded; report: files written, missing sections degraded).
- `1`: collection only, at least one device failed.
- `2`: argument, inventory or config error. This includes a missing `ssh_key`, invalid inventory JSON, a non-today
  collection date, and a license failure. A license failure exits 2 before any device connection.

The four daily wrappers add two codes around this contract: `3` when the pipeline lock is busy (the stage is skipped
before its `start` line, with a `skip=lock` line in `temp/recovery/pipeline-skips.log`) and `4` when the lock file
could not be opened. A `3` is retryable, not a failure. The recovery coordinator uses the same codes plus its own
fail-closed reasons; see [Missed-window recovery](../systems/recovery.md).

## Ground truth for the report

`reports/YYYY-MM-DD/analysis.json` is what analysis actually saw: per-device status, risks, health score, warnings
(`environment_unparsed`, `command_failed`). If the HTML disagrees with your expectation, read this file before blaming
the template. A day-level summary missing from the batch makes the report mark devices that have a meta file as batch
incomplete instead of silently healthy. Missing single-device JSON degrades that section, the exit code stays 0.
See [Day loading](../systems/analysis/day-loading.md) and [Risk engine](../systems/analysis/risk-engine.md).

## Collection issues

For each device and profile, `meta_<profile>.json` records every command: `ok`, byte count and non-blank state. Start
there. A command that returned a CLI reject phrase (`unrecognized command`, `unknown command`, `wrong parameter`,
`incomplete command found`, `ambiguous command`, `invalid input`, `invalid command`, `too many parameters`, from
`src/aion/cli_reject.py`) is marked `ok=false`. Then open the matching file in `raw/` to see the real device text. Older
days may lack the `nonblank` field. See [Collection](../systems/collection.md).

## SSH failure modes

- **Idle timeout.** The timer is idle, not wall-clock: new body data refreshes it, paging echo does not. The
  default is 300 seconds. On timeout the buffer already read is written to the raw file, so check the partial
  text.
- **Host key mismatch.** The connection is rejected. Never bypass it. Procedure in `docs/ops-ssh-hostkeys.md`.
- **Legacy KEX.** Old switches such as S5720 only offer SHA-1 key exchange, which is why `paramiko` is pinned to `<4`.
  An unexpected connect failure on an old switch after a dependency change is the first thing to check.
- **Paging disable noise.** A harmless `invalid` from the wrong vendor's `screen-length` command skips that attempt only.

Full detail: [SSH session](../systems/ssh-session.md).

## Cockpit issues

- **`database is locked` or busy.** Transient. The index connection retries and does not delete anything. Only confirmed
  corruption triggers removal of the SQLite files, after which the index is rebuilt from the file truth.
  If you suspect corruption, run `scripts/rebuild_cockpit_index.py`. The index is derived and safe to rebuild.
- **Blank page and a `frontend_missing` response.** `frontend/dist` is absent. Run `git pull` (dist is committed).
  Do not install Node on the collection machine. The API does not return 500 for this.
- **A day with no data.** Counts come back null. It is not a 500.
- **Acceptance check.** The skill in `.agents/skills/verify-cockpit/` runs the six-point cockpit acceptance check against
  `127.0.0.1:8766`, read-only, with a browser or CDP and HTTP. If it disagrees with the real source files, mark FAIL. Do
  not rewrite the standard to match a bad state.

See [SQLite index](../systems/cockpit/sqlite-index.md) and
[Read model and API](../systems/cockpit/read-model-and-api.md).

## Offline replay

To test a theory about the report without SSH:

1. Copy the day's `raw/` and `data/` to a scratch directory and set `AION_DATA_ROOT` to it.
2. Re-parse the `ok` raw files only.
3. Run `scripts/generate_daily_report.py` and compare to the original `analysis.json`.
4. Never run it against the production tree, and check production hashes are unchanged afterwards if you worked near it.

See
[Development workflow](development-workflow.md) and [Testing](testing.md).
