# LAN-121 follow-up — isolated cockpit, missed catch-up, dev-05 record

- Report time: 2026-10-15 evening +08 (China Standard Time). Task info was read at 16:46 +08.
- Machine: office collector `GOD-WORK`. Program root `D:\ai-om-platform`. Production `AION_DATA_ROOT` is unset.
- HEAD: `5b46d80611b10eaa6ce056f72136bcba0f5d85fc` (`LAN-121: record Phase 3 natural-schedule validation`).
- Sample day: **2026-10-14**, the last natural chain that finished Basic, Standard, the report, and registration.
- This pass did not start a scheduled task, did not collect, did not rebuild `data/cockpit.sqlite`, and did not change code, settings, or Task Scheduler. LAN-121 is not closed.
- Hostnames, management addresses, and configuration text are omitted. Devices are inventory ids.

The Phase 3 note (`docs/archive/LAN-121-phase3-2026-10-14.md`) left three items open. This note covers those three only.

## 1. Verdict

| Item | Result |
| --- | --- |
| Cockpit API, device detail, risk display, and export for 2026-10-14 | **PASS** on an isolated copy |
| 2026-10-15 missed Standard / report / registration | Investigated. Not caught up. No setting was changed |
| dev-05 `show running-config` idle timeout | Failure record kept. Root cause not assigned |

The 2026-10-14 natural chain stays **CONDITIONAL PASS**. Basic was 21/22 because dev-05 failed a required command. The cockpit gap from Phase 3 is now checked and matches the report. Missed-window recovery is still not a demonstrated safe catch-up.

## 2. Isolated cockpit

`scripts/run_cockpit_api.ps1` rebuilds the index in the resolved data root before it serves. That would rewrite production `data/cockpit.sqlite`, so it was not used.

The copy is `temp/lan121-cockpit-isolate/` (gitignored):

- `data/2026-10-14/` and `reports/2026-10-14/` copied from production. SHA-256 of `summary_basic.json`, `summary_standard.json`, `analysis.json`, `daily_inspection.html`, and `registration.xlsx` matches the production files and the Phase 3 table.
- `scripts/rebuild_cockpit_index.py --all-days --root` wrote only `temp/lan121-cockpit-isolate/data/cockpit.sqlite`. One indexed day: `2026-10-14`.
- `scripts/serve_cockpit_api.py` was started with `AION_DATA_ROOT` pointed at that copy and no `--root`, so the program root stayed the repo. `frontend/dist` was served from the repo. Bind was `127.0.0.1:8766`. The listener was stopped after the checks. The port was free again.
- Production `data/cockpit.sqlite` SHA-256 before and after is `a454747ee3f6f7faa70ab476a8c23e026785e57ca7997c9402521a7b350ca5be` (266240 bytes).

The isolated `day_index` row matches the production row on every column except `rebuilt_at` (`2026-10-14 04:15:02` in production, `2026-10-15 16:50:44` in the copy). All 22 `device_index` rows match on every column. The copy does not contain 2026-10-15, so the server's default date is `no_data`. Pages were opened with `?date=2026-10-14`.

### API

All of the following were HTTP against `http://127.0.0.1:8766`. Saved bodies are under `temp/verify-cockpit/lan121-20261014-isolate/` with hostnames and management addresses removed.

| Check | Result |
| --- | --- |
| `GET /api/overview?date=2026-10-14` | 200. `day_status=collect_failed`. `inventory_total` 22, `attempted` 22, `inspected` 22, `failed` 1, `not_run` 0, `high_risk` 10, `info` 0, `risk_total` 10. `analysis_health_score` 18. `analysis_risk_level` `CRITICAL`. Enabled inventory count is 22 |
| `GET /api/day?date=2026-10-14` | 200. Same counts, health, and level. 22 devices |
| `GET /api/history?date=2026-10-14` | 200. `days` length 14, ending `2026-10-14` |
| `GET /api/device/<first enabled id>?date=2026-10-14` | 200 |
| `GET /api/device/not-a-device?date=2026-10-14` | 404 `unknown_device` |
| `GET /api/overview?date=not-a-date` and `GET /api/day?date=2026/09/15` | 400 `invalid_date` |
| `GET /api/overview?date=2020-01-01` | `day_status=no_data`. `attempted`, `inspected`, `failed`, and `not_run` are JSON `null` |
| `GET /api/overview` | Date is 2026-10-15, not 2026-10-14 |
| Risk code and severity on `/api/day` | Same 13 rows as `analysis.json`: dev-05 P0 `collect_fail` and P1 `backup_missing`; dev-06 P1 `alarm_power_fault`; dev-07 P1 `alarm_chassis_fail`, P1 `alarm_optical_invalid`, P2 `alarm_port_down`; dev-08/11/12/13/20 P2 `alarm_port_down`; dev-14 and dev-15 P1 `env_fan_fault` |
| dev-05 display | `status=collect_failed`, `risk_level=P0`. Not `healthy` |
| Attention | Includes dev-05, dev-14, and dev-15 |
| Status counts | healthy 8, warning 9, collect_failed 1, parse_warning 4, critical 0, info 0 |
| No device with risks has `status=healthy` | Holds |
| `GET /export/daily_inspection.html?date=2026-10-14` and `registration.xlsx` | 200. SHA-256 equals the production files. HTML contains `2026-10-14`, `采集失败`, and `风扇故障` |
| Export for 2026-10-15, and `daily_inspection.md` | 404 (`export_missing` for the html) |
| `GET /raw/...` and `GET /backups/...` | 404 |
| dev-05 history `?date=2026-10-14&days=14` | 200. Same 14 collection dates as `/api/history` |

`/api/day` filter sets, using the page rule (`risk_level` / `status`, with `collect_failed` not treated as P0 unless the risk level is P0):

| Filter | Devices |
| --- | --- |
| all | 22 |
| P0 | dev-05 |
| P1 | dev-06, dev-07, dev-14, dev-15 |
| P2 | dev-08, dev-11, dev-12, dev-13, dev-20 |
| P3 | none |
| 采集失败 | dev-05 |

dev-05 is both P0 and `collect_failed`. The P0 set is not "every failed device" as a substitute for severity. On this day the only failed device is also P0.

Device payloads:

| Device | HTTP | Status | Risks | Backup label | Parse warnings |
| --- | --- | --- | --- | --- | --- |
| dev-05 | 200 | `collect_failed` / P0 | `collect_fail` P0, `backup_missing` P1 | 缺当日 | none |
| dev-14 | 200 | `warning` / P1 | `env_fan_fault` P1 | 与上次相同 | `environment_unparsed`, `command_failed` |
| dev-16 | 200 | `parse_warning` | none | 与上次相同 | three `environment_unparsed` |

`clock_unreliable` is false on all 22 devices. The "时钟不可信" path was not exercised. No device clock was treated as the trend axis.

### Rendered pages

Opened in a local browser at `http://127.0.0.1:8766` with `?date=2026-10-14`. Screenshots: `temp/verify-cockpit/lan121-20261014-isolate/home.png`, `day.png`, `device-dev-05.png`, `device-dev-14.png`, `device-dev-16.png`.

| Page | Visible state |
| --- | --- |
| `/` | Brand `AI-OM`. Date input `2026-10-14`. Headings `今日概览`, `健康分布`, `需关注`, `近 14 日`. Sidebar `清单 22 台`. Counts `已采 22 / 已巡检 22 / 失败 1 / 未跑 0 / 高风险(P0–P2) 10 / 提示(P3) 0`. Chip `采集失败`, code `collect_failed`. Matrix has 308 cells (22 × 14). Only the 2026-10-14 column is colored. Earlier cells are the empty color because those days were not copied into the isolate |
| `/day` | Date `2026-10-14`. Buttons `全部` `P0` `P1` `P2` `P3` `采集失败`. Unfiltered text `当前 22 台（共 22 台）`. Export hrefs `/export/daily_inspection.html?date=2026-10-14` and `/export/registration.xlsx?date=2026-10-14`. The dev-05 row shows P0 |
| `/device/dev-05` | Date `2026-10-14`. Risk severities `P0` and `P1` (two rows). `采集失败`, `basic fail`, `standard ok`, `缺当日`, `无解析提示`. Trend `aria-label` `CPU 与内存趋势`. Footer includes `横轴为采集日` |
| `/device/dev-14` | Severity `P1`, fan text present, `解析提示 2 条`, `与上次相同`, `横轴为采集日` |
| `/device/dev-16` | No risk rows, `当日无风险条目`, `解析提示 3 条`, `横轴为采集日` |

Per-button row counts after a click were not read back. The headless eval does not wait for the React update, so this pass does not claim a second painted frame for P0/P1/P2/P3/采集失败. The button labels and the unfiltered count were read from the page. The filtered id sets above are the page's own rule applied to `/api/day`.

## 3. Why 2026-10-15 did not catch up

Checked at 16:46 +08. No task was started or edited.

| Task | State | Last run | Last result | Next run | NumberOfMissedRuns | StartWhenAvailable | LogonType | EndBoundary | Repetition |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AI-OM-basic-daily | Ready | 2026-10-15 02:30:01 | 0 | 2026-10-16 02:30 | 0 | true | Interactive | empty | empty |
| AI-OM-standard-daily | Ready | 2026-10-14 03:30:01 | 0 | 2026-10-16 03:30 | 1 | true | Interactive | empty | empty |
| AI-OM-report-daily | Ready | 2026-10-14 04:00:01 | 0 | 2026-10-16 04:00 | 1 | true | Interactive | empty | empty |
| AI-OM-registration-daily | Ready | 2026-10-14 04:15:01 | 0 | 2026-10-16 04:15 | 1 | true | Interactive | empty | empty |

`MultipleInstances` is `IgnoreNew`. `WakeToRun`, idle, and network conditions are false. Execution limits are PT3H, PT4H, PT30M, and PT30M. `RestartCount` is 0. Triggers are daily. `Microsoft-Windows-TaskScheduler/Operational` is disabled and has 0 records, so there is no engine miss event.

Session and boot, from `Microsoft-Windows-TerminalServices-LocalSessionManager/Operational` and the Phase 3 boot times:

| Time | Event |
| --- | --- |
| 2026-10-15 02:30:02–02:34:06 | Basic wrapper runs, exit 0, 22/22 |
| 02:59:03 | Shutdown requested |
| 02:59:09 | Session 1 logoff (event 23) for the collector account |
| 03:00:32–03:01:51 | Reboots. `LastBootUpTime` 03:01:51. No later boot that afternoon |
| 03:30 / 04:00 / 04:15 | No interactive session. No Standard, report, or registration wrapper log |
| 08:59:28 | Session 1 logon (event 21), source local |
| 08:59:29 | Shell start (event 22). This matches the Phase 3 `explorer.exe` time |

From 02:59:09 until 08:59:28 there is no session logon. At the three trigger times the machine was up and the Task Scheduler service was running, and the interactive token was absent. `LogonType=Interactive` runs only in an existing interactive session.

At 16:46, about eight hours after that logon, `NumberOfMissedRuns` is still 1 on the three tasks. The documented StartWhenAvailable queue delay is 10 minutes (`ITaskSettings::get_StartWhenAvailable`). Nothing started near 09:09. The miss counter is cleared when the task runs. It was not cleared by the logon.

The same method remarks say the property applies only to time-based tasks that have an end boundary or that repeat infinitely. These four triggers have an empty `EndBoundary` and an empty repetition interval. The flag is stored as true. On this trigger shape it did not release the missed run after the session returned.

This is not the "machine was off, then all four start together" case. That case is already on disk:

| When | What the wrappers did |
| --- | --- |
| 2026-09-25 19:30:57 | Basic, Standard, report, and registration start in the same second. Report exit 2: `data\2026-09-25` does not exist. Registration exit 0 and rebuilds the index for that day |
| 2026-09-26 13:05:08 | Same pattern. Report exit 2 because the data directory does not exist. Registration exit 0 and rebuilds |
| 2026-10-08 08:52:20 | Same pattern. Report exit 2 in that second. Registration exit 0 at 08:52:21, before Basic (exit 0 at 08:56:49) and Standard (exit 0 at 08:56:01) finish |

`docs/ops-windows-basic-schedule.md` and the matching Standard, report, and registration schedule notes say two things that this evidence splits. A missed run is described as catching up after boot or logon. The same notes say that on wake the four jobs start in the same second, the report exits 2 before `data/` exists, and registration writes the index. The second sentence matches 2026-09-25, 2026-09-26, and 2026-10-08. The first sentence does not match 2026-10-15: the machine was already up, the user was logged off, and the later logon did not run the missed tasks. Those schedule notes were not edited in this pass.

### Proposal (not applied)

Do not make `StartWhenAvailable` effective on all four daily triggers. Putting a far `EndBoundary` on each of them, so the flag starts queueing, would release Standard, report, and registration together at the next logon and repeat the 2026-10-08 overlap.

Keep the four clock triggers for a normal night when the session already exists. 2026-10-14 showed that path in order and without overlap.

For recovery, one serial run of the existing wrappers, in order: Basic, Standard, report, registration. Not four `Start-ScheduledTask` calls. Not a fifth scheduled task in this proposal. Not a past `--date`. LAN-127 rejects historical collection. 2026-10-15 cannot be backfilled by collecting. Do not start that serial run as part of this note.

Guards to add before any such recovery is turned on, so a same-second start cannot publish an early report or an empty index:

1. A single-holder lock around the collect wrappers. If Standard starts while Basic is running, or before today's `summary_basic.json` exists, Standard exits without collecting.
2. The report wrapper already exits 2 when `data/<today>` is missing. Keep that.
3. Registration currently still writes `registration.xlsx` and rebuilds the index in that same second (exit 0 on the three dates above). It should exit without rebuilding when today's `analysis.json` is absent.

Leave `LogonType=Interactive`. The schedule notes require it so the task can read that user's `~/.ssh`. Switching to "run whether the user is logged on or not" is a separate account decision and is not part of this proposal.

A later interactive logon does not replay a daily trigger whose time already passed while the service was up. If same-day recovery after that pattern is required, it has to be one explicit serial entry after logon, with the lock and the predecessor checks above. It should no-op when today's registration already exists. That entry is not registered here.

## 4. dev-05 timeout record

The 2026-10-13 and 2026-10-14 failures were not retried and were not overwritten. There is no separate SSH session log. The batch wrapper log and the command meta are the session record. `logs/` has no filename containing `dev-05`, `session`, or `ssh`.

dev-05 basic, required command `show running-config` (`current_configuration`):

| Day | Device result | Device elapsed | Command ok | meta `bytes` | Error |
| --- | --- | --- | --- | --- | --- |
| 2026-10-13 | fail | 310s (02:31:05–02:36:15) | false | 12009 | idle timeout after 300.0s, buffered 11883 |
| 2026-10-14 | fail | 310s (02:31:06–02:36:16) | false | 12022 | idle timeout after 300.0s, buffered 11896 |
| 2026-10-15 | success | 11s (02:31:05–02:31:16) | true | 9678 | none |

The error text's buffered count is the Python string length at the raise. meta `bytes` is the UTF-8 length of the kept fragment. They are two measurements of one partial, not two buffers. The raw files are 12117, 12130, and 9678 bytes. Both failure files contain `[collect error]` and do not contain `[collect truncated]`. The 65536-byte cap was not hit. The success file has no error trailer.

The other six basic commands are `ok` on all three days, and each has the same `bytes` on all three days (`version` 842, `device_manuinfo` 670, `cpu` 23, `memory` 135, `interface_brief` 154, `interface_status` 4576). The wrapper log records dev-05 as `[fail]` on 2026-10-13 and 2026-10-14 and `[ok]` on 2026-10-15.

On both failure files the saved buffer is not a prompt under the session predicate, and it is not a paging marker in the 512-character tail window. Each file has one `More` match, ending 595 characters before the end of the payload, with 273 non-whitespace characters after that match on the same line. Whitespace after the last non-empty line does not change that. Running the success-path cleaner over the failure payload does not reproduce the 2026-10-15 file: the cleaned failure text and the success file differ by a leftover `More` line plus about ten lines each way. The success file is the cleaned command body. The failure file is the raw partial plus the error line.

That is the shape of the artifact. It is consistent with the idle-timeout path, which raises when the tail is not a prompt and not a tail `More` and no body byte arrives for 300s. It does not separate a device that stopped sending from a pager line the tail scanner did not classify. No code change and no environment change is made from this comparison.

The report already keeps the failure as P0 `collect_fail` and P1 `backup_missing`, with display status `collect_failed`. Section 2 shows the cockpit does the same.

## 5. Evidence

| What | Where |
| --- | --- |
| Isolated copy and its sqlite | `temp/lan121-cockpit-isolate/` |
| API extracts, page screenshots, listener note | `temp/verify-cockpit/lan121-20261014-isolate/` |
| Task settings and session events | `temp/lan121-phase3-followup/tasks.json`, `session-events-20261015.txt` |
| dev-05 metadata comparison | `temp/lan121-phase3-followup/dev05-compare.json` |
| Production chain already recorded | `docs/archive/LAN-121-phase3-2026-10-14.md` |

`temp/` is gitignored. Production raw, data, reports, backups, and `data/cockpit.sqlite` were not modified.
