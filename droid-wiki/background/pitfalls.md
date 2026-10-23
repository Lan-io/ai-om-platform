# Pitfalls

Active contributors: LanPZ, Lan-io

## Purpose

These are the danger zones, taken from `PROGRESS.md` (which records pitfalls next to the decisions), `AGENTS.md` and the docs. Each entry has a source reference. For the choices behind them, see [design decisions](design-decisions.md).

## Scheduler and reruns

| Pitfall | What to do | Source |
| --- | --- | --- |
| Same-second starts on 2026-09-25, 2026-09-26, and 2026-10-08 overlapped. Those starts predate the pipeline lock. No valid daily report exists for 2026-09-25 to 2026-10-08. | Do not start the four tasks together. `StartWhenAvailable` is already set and is not ordered recovery. The wrappers now exit 3 when `temp/recovery/pipeline.lock` is busy. That skip is not a queue. | `PROGRESS.md` scheduler findings (F-8) |
| After the 2026-10-15 reboot (Windows Update at 02:59 and 03:01), standard, report and registration did not run. They still showed `NumberOfMissedRuns=1` at 16:46 and at 2026-10-16 00:23. The operational log was disabled, so it does not state an engine reason. | Do not backfill 2026-10-15. Do not call missed-window catch-up fixed. Do not add an end boundary to force a release. The recovery coordinator is not registered, and `config/recovery.yaml` is not approved. | `PROGRESS.md` scheduler findings |
| A same-day rerun overwrites that date under `raw/`, `data/`, `reports/` and `backups/`. | Copy and hash the morning artifacts first. The 2026-10-10 supplementary pass did this with 694 files. | `PROGRESS.md` scheduler findings |
| Never re-collect a past date. The device state would be labeled with the wrong day. | The CLI now exits 2 on any `--date` that is not local today. Rebuild a past report with `generate_daily_report.py` from data on disk. There is no `--force-date`. | `PROGRESS.md` |
| Manual serial wrappers do not prove that catch-up works. | Do not mark the risk fixed without a separate ops decision. | `PROGRESS.md` scheduler findings |
| Do not run `--all` or raise concurrency unless the user asks for it. | Treat as a hard rule. | `AGENTS.md` Hard Rules |
| Do not collect when the machine is off the office network. | Do not start the four daily tasks together. These notes do not authorize a manual recollection or a 2026-10-15 backfill. | `PROGRESS.md`; `AGENTS.md` |
| A test that executes source-tree `scripts/run_*.ps1`, or holds the source tree's `temp/recovery/pipeline.lock`, can make a real daily stage exit 3 and append to the source tree's `temp/recovery/pipeline-skips.log`. | Copy `run_basic_all.ps1` and `_pipeline_lock.ps1` into a temp repo, hold that copy's lock, and leave `AION_DATA_ROOT` unset for the child. | `docs/ops-windows-recovery.md` |

See [scheduling](../features/scheduling.md) and [daily inspection workflow](../features/daily-inspection-workflow.md).

## Parsers and signals

| Pitfall | What to do | Source |
| --- | --- | --- |
| Collect passes only ok outputs to parsers, so a failed optional command looks like empty output. | Every new parser section must declare `inputs`. Otherwise its failures stay silent. A test checks that each declared input exists in the vendor command table. | `PROGRESS.md` |
| `inputs` must list only commands the parser actually reads. Huawei `trapbuffer` was read into `trap_count` but not declared, so a failure there stayed silent. | Declare it as its own `traps` input, not as a fallback of `logbuffer`. | `PROGRESS.md` |
| An ok command with empty output used to suppress `command_failed` when the parser fell through to a failed fallback. | Suppression follows the command the parser reads. Successful empty output (logs, "no information" notices) stays silent. | `PROGRESS.md` |
| Whitespace-only success has `bytes > 0` but no content. | Use the `nonblank` meta field (`bool(text.strip())`). Old meta without it keeps the `bytes` rule, so history is not reclassified. | `PROGRESS.md` |
| A field that is parsed but never consumed is a dead signal. `environment.fans` was parsed for 42 days. dev-14 and dev-15 showed `healthy` with `State : Fault` until it was wired into risks. | Wire every new parsed field into `load_day` or the risk engine. | `PROGRESS.md` |
| A CPU/memory `display health` table is not a temperature reading. | Use it as the temperature source only when it contains temperature rows. Otherwise leave it out of `inputs.temperature` so a failed `temperature` command still warns. Parsed USG and AC environment rows are not `environment_unparsed`. Other unrecognized text must still warn. `AboveUpper` is not a new P2. | `PROGRESS.md` (LAN-148) |
| A registered series may replace one standard command only when the verified software token is present. Text that is not an alarm table must not be declared as H3C `inputs.alarms`. | Read the token from the same-day basic identity. Unknown software keeps the generic command. Do not treat ordinary logs, or a CPU/memory `display health` table, as the missing partition. | `PROGRESS.md` (LAN-149) |
| `too many parameters` is now a CLI reject phrase, so Huawei `Error:Too many parameters found` marks a command not-ok. | Keep this in mind when a command seems to fail without output. | `PROGRESS.md` |

See [parsers](../systems/parsers/index.md), [day loading](../systems/analysis/day-loading.md) and [risk engine](../systems/analysis/risk-engine.md).

## Clocks and types

- `datetime.now(timezone.utc).date()` is the wrong clock near local midnight. Use the collector's local calendar day (`_local_today()`). The device clock is not used for this.
- `datetime.date.today` is immutable on Python 3.11 and cannot be patched. Tests patch `aion.cli._local_today` instead.
- Socket and `paramiko.Channel` I/O uses bytes. Encode `str` explicitly before sending. Source: `AGENTS.md` Tech Preferences.
- Private paramiko attributes need `cast(Any, ...)` or `# type: ignore[attr-defined]` with a reason. Do not disable type checks globally. Source: `AGENTS.md`; `docs/conventions.md`.
- A device clock can be unreliable. The cockpit uses the collection date on its x-axis in that case. Source: `docs/reporting.md`; `docs/archive/progress-phase0-5.md`.

## SQLite and the cockpit

- Never set `journal_mode=WAL` on a read-only connection (`open_index_readonly()`). It raises a read-only write error. Writable connections set WAL and `busy_timeout=5000`.
- Destructive recovery (`_remove_db_files()`) only runs on confirmed corruption. Lock contention, disk I/O and disk full errors must propagate and leave the database alone.
- Close every connection on every error path. A leaked handle caused `PermissionError: WinError 32` on Windows.
- A malformed `analysis.json` must produce null counts, not zero risks or a healthy status.
- `day_index.risk_total` counts devices with a P0 to P3 rollup, not risk rows. On the 2026-10-10 rerun it was 9 rows across 6 devices.
- The index rebuild runs inside the registration wrapper. A stopped cockpit API wrapper also rebuilds it, so starting it can change `data/cockpit.sqlite`.

See [sqlite index](../systems/cockpit/sqlite-index.md) and [read model and api](../systems/cockpit/read-model-and-api.md).

## Docs against code

- `docs/reporting.md` line 66 lists an empty power slot as P3 (INFO). In code, `src/aion/analysis/alarm_text.py` has a severity entry for `power_absent`, but the filter drops every `power_absent` finding ("planned spare, not a fault"). The same doc (line 81) says an empty slot is not a fault. The doc contradicts itself and the code follows the second statement. Report this kind of conflict. Do not pick a side silently. Source: `AGENTS.md` Source of Truth.
- The cockpit shows P1 as 中风险 while the report says HIGH. The mapping is pending review (F-9).
- Two ignore files do different jobs: `.gitignore` keeps runtime data and machine settings out of git, `.markdownlintignore` excludes markdown paths from lint. Never commit `raw/`, `data/`, `reports/`, `backups/`, `logs/` or `temp/`. Source: `docs/conventions.md`.

## Open items

| Item | State | Source |
| --- | --- | --- |
| H3C multi-chassis `display alarm` header (`Chassis Slot CPU Level Info`) was counted as an active alarm, and `max_severity` was null. | Closed on `fix/LAN-149` (not merged). Fixture is the sanitized 2026-10-22 S9810 capture `tests/fixtures/h3c_s9810_standard/alarm.txt`: one `ERROR` row, header not counted. | `PROGRESS.md` |
| `alarm_max_severity` is loaded but unused by scoring. | Open (F-6) | same |
| dev-05 `show running-config` idle-timed out at 300s on 2026-10-13, 2026-10-14 and 2026-10-16 (P0 `collect_fail`, P1 `backup_missing`). The stored raw shows an erased pager that hid the redrawn prompt; the reader now judges the visible screen. | Synthetic tests do not prove the live miss is gone. An open device record, not a code verdict. | `PROGRESS.md` |
| A device that an interrupted batch never reached has no `meta_<profile>.json` and no row status. | Open | `PROGRESS.md` |
| A single-device rerun is not reflected when a summary exists (B7). Trend `resolved` is wrong when today's source failed (B6). | Open | `PROGRESS.md` |
| Possible dev-14 and dev-15 FAN1 hardware fault. | Ops inspection requested | `PROGRESS.md` |

For tidy-up candidates, see `cleanup-opportunities/`. For the overall design, see [architecture](../overview/architecture.md).
