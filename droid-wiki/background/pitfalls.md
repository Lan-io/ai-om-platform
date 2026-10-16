# Pitfalls

Active contributors: LanPZ, Lan-io

## Purpose

These are the danger zones, taken from `PROGRESS.md` (which records pitfalls next to the decisions), `AGENTS.md` and the docs. Each entry has a ticket or section reference. For the choices behind them, see [design decisions](design-decisions.md).

## Scheduler and reruns

| Pitfall | What to do | Source |
| --- | --- | --- |
| Enabling `StartWhenAvailable` started all four jobs together after a gap. The wrappers have no lock. Batches were interrupted or failed, and no valid daily report exists for 2026-09-25 to 2026-10-08. | Do not turn catch-up on for all four tasks. Do not start the tasks together. Recovery runs in order: basic, standard, report, registration. This needs an ops decision. | LAN-121 Phase 2 and Phase 3; F-8 |
| After the 2026-10-15 reboot (Windows Update at 02:59 and 03:01), standard, report and registration did not run. Catch-up had not run them by 13:55, and the three tasks still showed `NumberOfMissedRuns=1` at 16:46. The daily triggers have no end boundary or repetition. | Do not backfill 2026-10-15. Do not call missed-window catch-up fixed. | LAN-121 Phase 3 and its follow-up |
| A same-day rerun overwrites that date under `raw/`, `data/`, `reports/` and `backups/`. | Copy and hash the morning artifacts first. The 2026-10-10 supplementary pass did this with 694 files. | LAN-121 supplementary, 2026-10-10 |
| Never re-collect a past date. The device state would be labeled with the wrong day. | The CLI now exits 2 on any `--date` that is not local today. Rebuild a past report with `generate_daily_report.py` from data on disk. There is no `--force-date`. | LAN-127, 2026-10-12 |
| Manual serial wrappers do not prove that catch-up works. | Do not mark the risk fixed without a separate ops decision. | LAN-121 supplementary |
| Do not run `--all` or raise concurrency unless the user asks for it. | Treat as a hard rule. | `AGENTS.md` Hard Rules |
| Do not collect when the machine is off the office network. | Follow the sequential catch-up order. | LAN-121 (2026-09-28); `AGENTS.md` |

See [scheduling](../features/scheduling.md) and [daily inspection workflow](../features/daily-inspection-workflow.md).

## Parsers and signals

| Pitfall | What to do | Source |
| --- | --- | --- |
| Collect passes only ok outputs to parsers, so a failed optional command looks like empty output. | Every new parser section must declare `inputs`. Otherwise its failures stay silent. A test checks that each declared input exists in the vendor command table. | LAN-125, 2026-10-11 |
| `inputs` must list only commands the parser actually reads. Huawei `trapbuffer` was read into `trap_count` but not declared, so a failure there stayed silent until review round 4. | Declare it as its own `traps` input, not as a fallback of `logbuffer`. | LAN-125 round 4 |
| An ok command with empty output used to suppress `command_failed` when the parser fell through to a failed fallback. | Suppression follows the command the parser reads. Successful empty output (logs, "no information" notices) stays silent. | LAN-125 round 2 |
| Whitespace-only success has `bytes > 0` but no content. | Use the `nonblank` meta field (`bool(text.strip())`). Old meta without it keeps the `bytes` rule, so history is not reclassified. | LAN-125 round 3 |
| A field that is parsed but never consumed is a dead signal. `environment.fans` was parsed for 42 days. dev-14 and dev-15 showed `healthy` with `State : Fault` until LAN-124 wired it into risks. | Wire every new parsed field into `load_day` or the risk engine. | LAN-124, 2026-10-10 |
| `environment_unparsed` warnings on S9810, S5120, AC6005, USG9560 and S5130S formats are expected. | The warning is the guardrail, not a regression. Leave it until parsers cover those formats. | LAN-124 F-4 |
| `too many parameters` is now a CLI reject phrase, so Huawei `Error:Too many parameters found` marks a command not-ok. | Keep this in mind when a command seems to fail without output. | LAN-124 |

See [parsers](../systems/parsers/index.md), [day loading](../systems/analysis/day-loading.md) and [risk engine](../systems/analysis/risk-engine.md).

## Clocks and types

- `datetime.now(timezone.utc).date()` is the wrong clock near local midnight. Use the collector's local calendar day (`_local_today()`). The device clock is not used for this. Source: LAN-127.
- `datetime.date.today` is immutable on Python 3.11 and cannot be patched. Tests patch `aion.cli._local_today` instead. Source: LAN-127.
- Socket and `paramiko.Channel` I/O uses bytes. Encode `str` explicitly before sending. Source: `AGENTS.md` Tech Preferences.
- Private paramiko attributes need `cast(Any, ...)` or `# type: ignore[attr-defined]` with a reason. Do not disable type checks globally. Source: `AGENTS.md`; `docs/conventions.md`.
- A device clock can be unreliable. The cockpit uses the collection date on its x-axis in that case. Source: LAN-71, LAN-51 (archive).

## SQLite and the cockpit

- Never set `journal_mode=WAL` on a read-only connection (`open_index_readonly()`). It raises a read-only write error. Writable connections set WAL and `busy_timeout=5000`. Source: LAN-123.
- Destructive recovery (`_remove_db_files()`) only runs on confirmed corruption. Lock contention, disk I/O and disk full errors must propagate and leave the database alone. Source: LAN-123.
- Close every connection on every error path. A leaked handle caused `PermissionError: WinError 32` on Windows. Source: LAN-123.
- A malformed `analysis.json` must produce null counts, not zero risks or a healthy status. Source: LAN-123.
- `day_index.risk_total` counts devices with a P0 to P3 rollup, not risk rows. On the 2026-10-10 rerun it was 9 rows across 6 devices. Source: LAN-121 supplementary.
- The index rebuild runs inside the registration wrapper. A stopped cockpit API wrapper also rebuilds it, so starting it can change `data/cockpit.sqlite`. Source: LAN-121 Phase 3 (the API wrapper rebuilds the index, so it was not started in that pass).

See [sqlite index](../systems/cockpit/sqlite-index.md) and [read model and api](../systems/cockpit/read-model-and-api.md).

## Docs against code

- `docs/reporting.md` line 66 lists an empty power slot as P3 (INFO). In code, `src/aion/analysis/alarm_text.py` has a severity entry for `power_absent`, but the filter drops every `power_absent` finding ("planned spare, not a fault"). The same doc (line 81) says an empty slot is not a fault. The doc contradicts itself and the code follows the second statement. Report this kind of conflict. Do not pick a side silently. Source: `AGENTS.md` Source of Truth.
- The cockpit shows P1 as 中风险 while the report says HIGH. The mapping is pending review. Source: LAN-124 F-9.
- Three ignore files do different jobs. Do not copy one into another: `.gitignore` keeps files out of git, `.cursorindexingignore` keeps them out of the default AI index, and `.cursorignore` hides secrets on a best-effort basis. Never put `raw/`, `data/`, `reports/` or `资料库/` in `.cursorignore`. Source: `docs/conventions.md`.

## Open items

| Item | State | Source |
| --- | --- | --- |
| H3C multi-chassis `display alarm` header (`Chassis Slot CPU Level Info`) is counted as an active alarm, and `max_severity` becomes null. Scoring is unaffected. | Open (F-5) | `PROGRESS.md` Next Steps |
| `alarm_max_severity` is loaded but unused by scoring. | Open (F-6) | same |
| dev-05 `show running-config` idle-timed out at 300s on 2026-10-13 and 2026-10-14 (P0 `collect_fail`, P1 `backup_missing`). A success on 2026-10-15 does not identify the cause. | An open device and session record, not a code verdict. | LAN-121 Phase 3 follow-up |
| A device that an interrupted batch never reached has no `meta_<profile>.json` and no row status. | Open | LAN-125 follow-ups |
| A single-device rerun is not reflected when a summary exists (B7). Trend `resolved` is wrong when today's source failed (B6). | Open | LAN-125 follow-ups |
| Possible dev-14 and dev-15 FAN1 hardware fault. | Ops inspection requested | LAN-124 |

For tidy-up candidates, see `cleanup-opportunities/`. For the project timeline, see [lore](../lore.md). For the overall design, see [architecture](../overview/architecture.md).
