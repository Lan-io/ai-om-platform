# LAN-121 Phase 4 — isolated cockpit, missed daily batch, dev-05 timeout

The check below closed at 2026-10-16 00:23 and left the dev-05 cause unresolved. Section 10, written after the 02:30 batch the same day, identifies that cause from stored raw. It does not change the cockpit or scheduler results in sections 1–9.

- Collector: `GOD-WORK`. Time zone: China Standard Time.
- Check window: host clock `2026-10-15 23:54:31 +08` through smoke-task removal `2026-10-16 00:23:12 +08`. The clock crossed midnight during the check.
- Program root and resolved data root: `D:\ai-om-platform`. `AION_DATA_ROOT` is unset. `paths.data_root` in settings is empty, so `resolve_data_root()` is the repo root.
- Branch: `main`. HEAD at the check: `d8163b85e17e924f6cbda4bbb06d1e6fbab83059` (`LAN-121: record isolated cockpit check and the missed catch-up`). `git fetch origin` left `origin/main` at `5b46d80611b10eaa6ce056f72136bcba0f5d85fc`. Local `main` is ahead by that one commit.
- Worktree: untracked `.factory/` and `droid-wiki/` were already present. They were not staged. This pass did not commit or push. See section 9.
- Sample day: **2026-10-14**, the last day with Basic, Standard, the report, and registration on disk.
- This pass did not collect, did not call `Start-ScheduledTask`, did not run `scripts/run_cockpit_api.ps1`, did not rebuild the production index, and did not change code, settings, inventory, license, SSH parameters, or the four production tasks. LAN-121 stays **In Review**.
- Hostnames, management addresses, usernames, and key material are omitted. Devices are inventory ids. Evidence files under `temp/lan121-phase4-20261015/` are gitignored.

## 1. Verdict

| Item | Result |
| --- | --- |
| Cockpit HTTP API | **PASS** |
| Frontend render | **PASS** |
| Production-task miss root cause | **PARTIALLY CONFIRMED** |
| Safe serial recovery | **NOT VERIFIED** |
| dev-05 root cause | **UNRESOLVED** in this pass. Identified later in section 10 |
| Overall | **CONDITIONAL PASS** |

The API result does not close the ticket. Closing LAN-121 still needs three kinds of evidence:

1. One reviewed serial recovery on a current local today (Basic, then Standard, then report, then registration), with a single holder and a predecessor check at each stage. Four independent catch-up starts are not that test. 2026-10-15 stays incomplete.
2. Scheduler evidence for the actual miss shape: the machine is up, the interactive session is absent at 03:30/04:00/04:15, and an interactive logon happens hours later. The operational log is disabled, so that engine decision is not on disk. The smoke test below is a different trigger shape.
3. A dev-05 root cause. The 2026-10-13 and 2026-10-14 idle timeouts are confirmed records. The 2026-10-15 success does not identify the cause. Section 10 supplies this item from stored raw. It does not close the ticket: items 1 and 2 are still open.

## 2. Phase A — field state

Read-only. No task was started and no production file was written by the survey.

At `2026-10-15 23:54:31 +08`:

- Last boot `2026-10-15 03:01:51`.
- Ports 8765, 8766, and 8767 were free. No Basic, Standard, report, registration, or cockpit API process was running.
- The four production tasks were Ready. `AI-OM-cleanup-weekly` is not registered.

| Task | Last run | Last result | Next run | Missed |
| --- | --- | --- | --- | --- |
| `AI-OM-basic-daily` | 2026-10-15 02:30:01 | 0 | 2026-10-16 02:30:00 | 0 |
| `AI-OM-standard-daily` | 2026-10-14 03:30:01 | 0 | 2026-10-16 03:30:00 | 1 |
| `AI-OM-report-daily` | 2026-10-14 04:00:01 | 0 | 2026-10-16 04:00:00 | 1 |
| `AI-OM-registration-daily` | 2026-10-14 04:15:01 | 0 | 2026-10-16 04:15:00 | 1 |

The same four Last/Result/Missed values were still present at `2026-10-16 00:23:12 +08`, after the API process had been stopped and the temporary task removed.

### Production sqlite

`data/cockpit.sqlite` before the API start and after the API stop:

| | Value |
| --- | --- |
| SHA-256 | `a454747ee3f6f7faa70ab476a8c23e026785e57ca7997c9402521a7b350ca5be` |
| Size | 266240 |
| Days | 63, `2026-08-10` through `2026-10-14` |
| 2026-10-15 row | absent |
| Schema | `day_index`, `device_index`, `schema_meta` version 2; `user_version` 0 |

2026-10-14 `day_index`: data and reports present, basic 22/22/21/1, standard 22/22/22/0, inspected 22, `high_risk_count` 10, `info_risk_count` 0, `risk_total` 10, health 18, `CRITICAL`, `rebuilt_at` `2026-10-14 04:15:02`, `device_index` rows 22.

Sidecars were already present before this pass and matched after the API stop. They were not deleted.

| File | Size | SHA-256 |
| --- | --- | --- |
| `data/cockpit.sqlite-wal` | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `data/cockpit.sqlite-shm` | 32768 | `fd4c9fda9cd3f9ae7c962b0ddf37232294d55580e1aa165aa06129b8549389eb` |

### 2026-10-14 artifacts

Hashes match the Phase 3 report.

| File | SHA-256 | Size | Notes |
| --- | --- | --- | --- |
| `summary_basic.json` | `a27c447596cc0123020b4f8705d9f7269bc488f4e5af1f96866671a07cb17f54` | 4802 | success false; 21 ok, dev-05 fail; 02:30:02–02:39:05 |
| `summary_standard.json` | `8a8551b57a9134894b313579e8963455528ec2b273c80ebf288f7ccc981facf5` | 4768 | success true; 22 ok; 03:30:01–03:33:22 |
| `analysis.json` | `1e4cf32523bcc0dd5409792c5f6f26fff0b266617f1b7387d13d40bc6155ae73` | 102911 | health 18, CRITICAL, 13 risk rows, `risk_devices` 10 |
| `daily_inspection.html` | `9fe954b1df873a900c01524e9764fb432f8363a7798412ef3414ed025703dfa3` | 101213 | label 健康分 is 18 |
| `registration.xlsx` | `a039a56a745ffe6cc37a07a2ba2b827544de52993f26ca483c16ba870fee74fe` | 10103 | present |
| `daily_inspection.md` | | | absent |

`analysis.json` outcomes: ok 8, risk 10, parse_warning 4. Counts: `fail_devices` 1, `alarm_devices` 7, `backup_missing` 1, `backup_changed` 4, `ok_devices` 8, `parse_warning_devices` 4, `risk_devices` 10.

Risk rows, same multiset in `analysis.json` and in `GET /api/day`. Order differs. `risk_total` 10 is the device count. 13 is the row count.

| Device | Severity | Code | Deduction |
| --- | --- | --- | --- |
| dev-05 | P0 | `collect_fail` | 20 |
| dev-05 | P1 | `backup_missing` | 6 |
| dev-06 | P1 | `alarm_power_fault` | 8 |
| dev-07 | P1 | `alarm_chassis_fail` | 8 |
| dev-07 | P1 | `alarm_optical_invalid` | 6 |
| dev-07 | P2 | `alarm_port_down` | 3 |
| dev-08 | P2 | `alarm_port_down` | 3 |
| dev-11 | P2 | `alarm_port_down` | 3 |
| dev-12 | P2 | `alarm_port_down` | 3 |
| dev-13 | P2 | `alarm_port_down` | 3 |
| dev-14 | P1 | `env_fan_fault` | 8 |
| dev-15 | P1 | `env_fan_fault` | 8 |
| dev-20 | P2 | `alarm_port_down` | 3 |

Wrapper bounds: basic `02:30:01` exit 1 at `02:39:05`; standard `03:30:01` exit 0 at `03:33:22`; report `04:00:01` exit 0 at `04:00:03`; registration `04:15:01` exit 0 at `04:15:02`.

### 2026-10-15 left incomplete

Basic is still a complete 22/22 success. Standard, the report, and registration are still absent. This pass did not generate them.

| Item | State |
| --- | --- |
| `data/2026-10-15/` | 22 device directories, `summary.json`, `summary_basic.json` |
| `summary_basic.json` | success true; started `02:30:02`, finished `02:34:06`; 22 ok; SHA-256 `ac93016958d1f3c1714fe1bb765ddbf345d4cc060fa1243715c5b9e389fa85b5`; size 4765 |
| `summary_standard.json` | absent |
| `reports/2026-10-15/` | absent |
| `raw/2026-10-15/` | 22 device directories |
| `logs/basic-all-2026-10-15.log` | present; start `02:30:02`, exit 0 at `02:34:06` |
| standard / report / registration logs | absent |
| sqlite day | absent |

The collector date during documentation was already 2026-10-16. A collection now would write today. LAN-127 rejects a non-today `--date`. A report-only generation for 2026-10-15 would still lack standard data. Neither was run.

## 3. Phase B — isolated HTTP API

`scripts/serve_cockpit_api.py --root` sets both the data root and the program root to that directory. The isolate therefore contains the copied sqlite, the copied day trees, `frontend/dist/`, and a redacted `docs/device-inventory.json`.

Isolate: `temp/lan121-phase4-20261015/isolate`. Built once. No index rebuild. 2026-10-15 was not copied. History copies are the days that exist from 2026-10-01 through 2026-10-14. `data/` and `reports/` are both absent for 2026-10-03 and 2026-10-05, matching production. Copied sqlite SHA-256 matched production at copy time. Inventory copy keeps id, vendor, role, site, enabled, tags, model, and device_type, and drops hostname, management address, SSH key, username, auth method, port, notes, and last-verified.

Command:

`python scripts/serve_cockpit_api.py --root "<isolate>" --port 8767`

The process printed `[ok] cockpit http://127.0.0.1:8767` and served `isolate\frontend\dist`. The listener was `127.0.0.1:8767` only (python pid 4700). It was not bound to `0.0.0.0`. Startup did not collect and did not open a device session. Production sqlite hash was unchanged after the process was stopped. Ports 8766 and 8767 were free again.

HTTP checks below were taken before a later isolate-only display scrub. Export hashes therefore still match the production archives.

| Request | Status | Result |
| --- | --- | --- |
| `GET /` | 200 | 416 bytes, `text/html`, root node and one script. SHA-256 `72b8872be61b05b5eebbab4cf32846585dd33b840ed92127fa315eec44f1da49` |
| `GET /api/overview?date=2026-10-14` | 200 | `collect_failed`; counts 22/22/22/1/0; high_risk 10; info 0; `risk_total` 10; health 18; `CRITICAL` |
| `GET /api/day?date=2026-10-14` | 200 | same counts, health, and level; 22 devices; 13 risk rows |
| `GET /api/history?date=2026-10-14&days=14` | 200 | 14 days, `2026-10-01` through `2026-10-14` |
| `GET /api/device/dev-05?date=2026-10-14` | 200 | `collect_failed` / P0; basic fail; standard ok; `collect_fail` P0 and `backup_missing` P1 |
| `GET /api/device/dev-14?date=2026-10-14` | 200 | `warning` / P1; `env_fan_fault` |
| `GET /api/device/dev-15?date=2026-10-14` | 200 | `warning` / P1; `env_fan_fault` |
| `GET /api/device/dev-05/history?date=2026-10-14&days=14` | 200 | same 14 days; sample day `collect_failed` / P0 |
| `GET /export/daily_inspection.html?date=2026-10-14` | 200 | SHA-256 matches isolate and production html |
| `GET /export/registration.xlsx?date=2026-10-14` | 200 | SHA-256 matches isolate and production xlsx |
| `GET /export/daily_inspection.html?date=2026-10-13` | 200 | SHA-256 `d89f56350af16ecfd9b475e0ad611bb461a1056b1c4874214c6cf210b89d895d`, that day's file, different from 2026-10-14 |
| `GET /export/registration.xlsx?date=2026-10-13` | 200 | SHA-256 `2f27f11eeda0440f3450809f98908833697285ae36a86ba921bb9a61b6793042`, that day's file |
| `GET /export/daily_inspection.html?date=2026-10-15` | 404 | date was not copied |
| `GET /raw/2026-10-14/dev-05/show_running-config.txt` | 404 | |
| `GET /data/2026-10-14/summary_basic.json` | 404 | |
| `GET /backups/` | 404 | |
| `GET /reports/2026-10-14/daily_inspection.html` | 404 | |
| `GET /logs/basic-all-2026-10-14.log` | 404 | |
| `GET /temp/` | 404 | |
| `GET /raw/../data/cockpit.sqlite` | 404 | |
| `GET /..%2Fdata/cockpit.sqlite` | 404 | |
| `GET /%2e%2e/data/cockpit.sqlite` | 404 | |
| `GET /frontend/dist/../../data/cockpit.sqlite` | 404 | |

Overview status counts: healthy 8, info 0, warning 9, critical 0, collect_failed 1, not_run 0, no_data 0, parse_warning 4. No device with `status=healthy` has risk rows. Day, history, and dev-05 history agree on the sample date. The day risk list and `analysis.json` are the same 13-row multiset in a different order.

`risk_total` 10 and the 13 risk rows were not mixed.

## 4. Phase B — rendered pages

Chrome is installed at `C:\Program Files\Google\Chrome\Application\chrome.exe`. Headless Chrome used a temporary user-data directory under the evidence folder and remote debugging port 9223. Playwright was not installed. The user's default Chrome profile was not used.

Pages were opened on the isolate with `?date=2026-10-14` after an isolate-only scrub of hostname and management-address strings in JSON and in `device_index` text columns. That scrub rewrote 1829 isolate JSON files, did not rewrite html or xlsx, and did not touch production. The API process was still the same process; it reads files per request. No index rebuild.

| Page | Render | What was on the page |
| --- | --- | --- |
| `/` | 1405 chars, not blank, script 1, style 1 | Date `2026-10-14`. Chip `采集失败` / `collect_failed`. Counts 已采 22 / 已巡检 22 / 失败 1 / 未跑 0 / 高风险(P0–P2) 10 / 提示(P3) 0. Distribution 健康 8 / 提示 0 / 解析提示 4 / 中风险 9 / 高风险 0 / 采集失败 1 / 未跑 0 / 无数据 0. Coverage 12/14. Clock-unreliable 0. Parse-warning devices 8. Backup 正常 17 / 缺失 1 / 有变化 4 / 无字段 0 |
| `/day` | 966 chars, not blank | Same date and failure chip. One `采集失败` P0 row at CPU 1% / memory 27% / 缺当日. P1 rows include CPU 32% / 64% and 40% / 68%, which match the dev-14 and dev-15 detail pages. The day table does not print the fan sentence; the detail pages do |
| `/device/dev-05` | 576 chars, not blank | `采集失败` / `collect_failed`. basic fail, standard ok. P0 text for the required-command failure. P1 text for the missing backup. CPU 1%, memory 27%, 连续未恢复 2 天. The status word 健康 is absent |
| `/device/dev-14` | 651 chars, not blank | `中风险` / `warning`. P1 `风扇故障（环境表）：1/FAN1`. CPU 32%, memory 64% |
| `/device/dev-15` | 651 chars, not blank | `中风险` / `warning`. P1 `风扇故障（环境表）：1/FAN1`. CPU 40%, memory 68% |

Console: the home page logged one 404 for `/favicon.ico`. Day, dev-05, dev-14, and dev-15 had empty console and network-failure lists. No blank page and no missing script or stylesheet.

The cockpit home does not render the numeric analysis health score. The string 健康分 occurs only as part of the label 健康分布. The home matrix includes the inventory id `dev-18`, and the day table includes a P2 row whose CPU cell is `18% / 23%`. Neither of those is the health score. The score 18 is `analysis_health_score` on the API and the 健康分 value in `daily_inspection.html`.

Screenshots and DOM text are under `temp/lan121-phase4-20261015/ui/`. They are not committed.

## 5. Phase C — scheduler miss

Task XML was exported read-only. User ids were redacted in the evidence copy. The live tasks were not edited.

All four production tasks:

- Principal `LogonType` Interactive, `RunLevel` Limited.
- Action `powershell.exe -NoProfile -ExecutionPolicy Bypass -File` the matching `D:\ai-om-platform\scripts\run_*.ps1`. Working directory `D:\ai-om-platform`.
- Daily trigger, `DaysInterval` 1, `EndBoundary` empty, repetition interval empty, repetition duration empty.
- `StartWhenAvailable` true. `MultipleInstances` IgnoreNew. `WakeToRun` false. `DisallowStartIfOnBatteries` false. `StopIfGoingOnBatteries` false. `RunOnlyIfNetworkAvailable` false. `RunOnlyIfIdle` false. `AllowDemandStart` true. `RestartCount` 0.

| Task | Start boundary | Time limit |
| --- | --- | --- |
| basic | `2026-08-17T02:30:00+08:00` | PT3H |
| standard | `2026-08-17T03:30:00+08:00` | PT4H |
| report | `2026-08-18T04:00:00+08:00` | PT30M |
| registration | `2026-08-21T04:15:00+08:00` | PT30M |

The registration task description is `AI-OM-Platform daily device registration.xlsx (after report 04:00)`. The action is still `run_registration_daily.ps1`. The description was not edited.

`Microsoft-Windows-TaskScheduler/Operational` `IsEnabled=False`. A query for that log returned no matching events. The log was not enabled. There is no scheduler engine event for the 2026-10-15 triggers.

### Machine timeline, 2026-10-15

| Time | Event |
| --- | --- |
| 02:30:02–02:34:06 | Basic wrapper runs, exit 0 |
| 02:59:03 | User32 1074, `MoUsoCoreWorker.exe`, planned restart, Service Pack, reason `0x80020010`, as SYSTEM |
| 02:59:09 | Session 1 logoff, event 23 |
| 03:00:32–03:00:46 | Event log stop, kernel shutdown, kernel start |
| 03:01:38 | TrustedInstaller planned OS-upgrade restart, reason `0x80020003` |
| 03:01:40–03:01:43 | Event log stop, shutdown |
| 03:01:51 | Boot (`LastBootUpTime`) |
| 03:02:03 | Event log started |
| 08:59:28 | Next session logon, event 21, local |
| 08:59:29 | Shell start, event 22 |

No session logon exists between 02:59:09 and 08:59:28. At 03:30, 04:00, and 04:15 the machine was up and the interactive session was absent. `NumberOfMissedRuns` was still 1 at 00:23 on 2026-10-16, about 15 hours after that logon. A later logon did not clear the counter. The counter stays until the task runs.

This is a different shape from the same-second overlap already on disk:

| Day | Shared start | Exits |
| --- | --- | --- |
| 2026-09-25 | 19:30:57 | basic exit 1 at 19:32:39; standard exit 1 at 19:32:39; report exit 2 at 19:30:57; registration exit 0 at 19:30:57 |
| 2026-09-26 | 13:05:08 | basic and standard have a start line and no `exit=` footer in this read; report exit 2 at 13:05:08; registration exit 0 at 13:05:08 |
| 2026-10-08 | 08:52:20 | basic exit 0 at 08:56:49; standard exit 0 at 08:56:01; report exit 2 at 08:52:20; registration exit 0 at 08:52:21 |

2026-10-13 and 2026-10-14 are the serial chain. 2026-10-15 has only the basic log.

### Documented StartWhenAvailable rule

`ITaskSettings::get_StartWhenAvailable` remarks (Microsoft Learn, taskschd.h): the property applies only to time-based tasks with an end boundary or time-based tasks set to repeat infinitely. Tasks released by this property are queued and start after a delay. The default delay is 10 minutes.

The four production triggers have an empty end boundary and an empty repetition interval. Whether a daily trigger with no end date counts as "repeat infinitely" is not settled by an engine event on this machine.

### Smoke test

One temporary task, `AI-OM-LAN121-TEST-20261016`, registered at `2026-10-16 00:05:45 +08`.

- Action: `temp/lan121-phase4-20261015/smoke_mark.ps1`, which writes `smoke-marker.txt` and exits 0. It does not call a production wrapper.
- One-time trigger `StartBoundary` `2026-10-16T00:02:45+08:00` (about three minutes before registration). `EndBoundary` empty. Repetition empty.
- `StartWhenAvailable` true. `LogonType` Interactive, principal taken from the basic task object. `MultipleInstances` IgnoreNew. Limit PT5M.
- `Start-ScheduledTask` was not called.
- The four production tasks were Ready before registration. Their Last/Result/Missed values did not change.

Observation through `2026-10-16 00:21:48 +08` (the waiter then appended `done`; process exit 0, runtime about 492 seconds):

| Field | Value |
| --- | --- |
| State | Ready |
| LastRunTime | 1999-11-30 00:00:00 (never run) |
| LastTaskResult | 267011 (`SCHED_S_TASK_HAS_NOT_RUN`) |
| NumberOfMissedRuns | 0 |
| Marker file | absent |

The documented 10-minute queue measured from 00:02:45 would fall at 00:12:45. The last poll was about nine minutes after that, and the task had not started. `NumberOfMissedRuns` stayed 0, so an already-past one-time trigger was not recorded as a missed run of an armed trigger. The production daily tasks do show `NumberOfMissedRuns=1`.

The task was unregistered at `2026-10-16 00:23:12 +08`. `Get-ScheduledTask` then found no task of that name. The marker file was still absent. The four production tasks were Ready with the Last/Result/Missed/Next values in the table above.

This smoke test covers an already-past one-time trigger while an interactive session was already present. It does not reproduce "reboot with no interactive session, then logon hours later." It does not show that the 2026-10-15 miss is fixed.

### Classification

Confirmed facts:

- Basic ran on 2026-10-15 and exited 0 at 02:34:06, 22/22.
- Windows Update restarted the machine at 02:59 and again at 03:01. Boot time is 03:01:51.
- The interactive session logged off at 02:59:09 and the next logon was 08:59:28.
- Standard, report, and registration have no wrapper log and no output for 2026-10-15. Last run remains 2026-10-14. `NumberOfMissedRuns` remains 1 through 2026-10-16 00:23.
- Those three triggers are Interactive daily triggers with `StartWhenAvailable` true, an empty end boundary, and an empty repetition interval.
- The 2026-09-25, 2026-09-26, and 2026-10-08 logs show four wrappers starting in the same second. 2026-10-15 does not.

Confirmed cause, limited to what the files and the task objects show:

- The three later jobs did not execute. Their absence is the missing logs, the missing report directory, the missing sqlite day, and a missed-run count that the later logon did not clear.
- At the clock times 03:30, 04:00, and 04:15 the recorded session state was "machine up, no interactive logon."

Unproven inference:

- That the empty end boundary is the reason `StartWhenAvailable` left the three daily tasks queued forever. The Microsoft remark and the task XML are consistent with that reading. The operational log has no event that says so. The smoke test used a one-time trigger, and its missed count stayed 0, so it is not the same counter behavior as the production daily tasks.
- That `LogonType=Interactive` is the engine's stated reason for skipping the 03:30 trigger. The principal is Interactive and the session log shows no user. The scheduler channel that would record the skip is disabled.

### Safe serial recovery (design only, not run)

Do not add an end boundary to all four daily triggers. A far end boundary that makes `StartWhenAvailable` apply to every task would release them together and repeat the 2026-10-08 overlap. Do not call `Start-ScheduledTask` on the four production tasks as a group. Leave `LogonType` Interactive; the schedule notes require the interactive user's SSH directory.

Proposed separate change, for a later ticket and an explicit approval:

- One recovery entry after an interactive logon, with a single holder lock.
- Order: Basic, then Standard, then report, then registration/index.
- Standard proceeds only when today's `summary_basic.json` exists. The report wrapper already exits 2 when today's data directory is missing. Registration must not rebuild the index when today's `analysis.json` is absent.
- Each stage checks its own artifacts and that the date is the collector's local today.
- Run only when the office network is available. Do not pass a past `--date` (LAN-127).
- Acceptance: one observed serial run, predecessor failures when the previous artifact is missing, and a check that the other three production tasks did not start in the same second. 2026-10-15 is not the date of that run.

This design was not executed. Safe serial recovery stays **NOT VERIFIED**.

## 6. Phase D — dev-05 `show running-config`

Existing `raw/` and `meta_basic.json` only. No new SSH session. No timeout, retry, paging, or basic command-table change.

The command is `current_configuration` / `show running-config`, required. The idle-timeout text in the meta files names the host; the evidence copy replaces that host. Sizes below are the stored values.

| Day | Device window | Command ok | Meta bytes | Idle text | Raw size | Raw SHA-256 | More count | Tail has More |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-10-13 | 02:31:05–02:36:15 | false | 12009 | 300.0s, buffered 11883 | 12117 | `f809a9b847830742afc1eae9037b0587c94b7614df00a69487fc2133aeb2e56f` | 1, 722 bytes before the end | no |
| 2026-10-14 | 02:31:06–02:36:16 | false | 12022 | 300.0s, buffered 11896 | 12130 | `b552c51001fb004fd3969d360070b144c05f24414268ae369992de8ac1b9ce77` | 1, 722 bytes before the end | no |
| 2026-10-15 | 02:31:05–02:31:16 | true | 9678 | none | 9678 | `527068093d45fa49b1979c2f8a8803360abd295656a1876273c22f6d06bf76a3` | 0 | no |

Failure days: device `success` false, error `One or more required commands failed`. Raw contains `[collect error]` and does not contain `[collect truncated]`. The 65536-byte cap was not reached. The raw file is larger than the buffered count because the error line is stored with the partial output.

2026-10-15: device `success` true, no error line. Batch wrapper exit 0 at 02:34:06, eligible/attempted/succeeded 22, failed 0. 2026-10-13 wrapper exit 1 at 02:39:04 and 2026-10-14 wrapper exit 1 at 02:39:05, succeeded 21, failed 1, the failed id being dev-05.

The other six basic commands are `ok` on all three days. Meta byte lengths match: version 842, device_manuinfo 670, cpu 23, memory 135, interface_brief 154, interface_status 4576. File hashes do not all match. `show_device_manuinfo.txt`, `show_cpu-usage.txt`, and `show_ip_interface_brief.txt` are the same hash across the three days. `show_version.txt`, `show_memory.txt`, and `show_interface_status.txt` keep the same length and differ in content. This pass did not diff that text.

Meta has no per-command start or end. The `[cmd]` log lines have no timestamps. On the failure days the device window is about 310 seconds, and the error text says 300 seconds without data, so the other commands plus session setup are about 10 seconds by subtraction.

`logs/` has no filename containing `paramiko` or `ssh`. There is no separate session log to compare with the idle timer.

The batch failed because one required command failed. The other basic commands succeeded, so the SSH session had already returned data for those commands. The next day's success shows the device can return a full `show running-config` (9678 bytes, no More token, about 11 seconds). That alternation does not identify a device-side stall versus a pager or tail classification in the client.

`_paging_more_span` / `_strip_tail_paging_more` treat a More marker at the buffer tail. The stored failure has one More token 722 bytes before the end, and the tail does not end with More. This pass did not re-run the paging cleaner on the partial, and it did not decide whether that token is a pager prompt or incidental text.

### dev-05 classification

1. Confirmed phenomenon: on 2026-10-13 and 2026-10-14 the required `show running-config` stopped accepting data and hit the 300-second idle timeout with about 11.9 KB buffered. The raw partial was kept with `[collect error]`. The device row is fail, the batch exit is 1, and the 2026-10-14 report keeps P0 `collect_fail` and P1 `backup_missing`. On 2026-10-15 the same command finished in about 11 seconds with 9678 bytes and the batch was 22/22. The other six basic commands succeeded on all three days.
2. Supportable possibilities, not chosen: the device stopped sending after a partial config; a More prompt was left off the tail, so the tail-only pager did not continue; the two different partial lengths (11883 and 11896 buffered) are two stops in the same region of the config. The successful shorter file on 2026-10-15 shows a completed read of a different size, which is compatible with either a device that sometimes stalls or a client that sometimes fails to finish the page sequence.
3. Missing evidence: per-command timestamps, a Paramiko or session log, a classification of the mid-buffer More token, and a byte diff of the partial against the successful config. Those diffs would contain configuration text and were not copied into this report.
4. Next low-risk evidence, on a future failure only: keep the existing partial raw; record per-command start, end, and byte counts in the collector log without raising the timeout; if a session debug log is enabled for one device, redact the host before it is archived. Do not re-collect 2026-10-13 or 2026-10-14. Do not change the 300-second idle timeout until that evidence exists.

Root cause stays **UNRESOLVED** for this pass. Section 10 later assigns it from these same partials plus the 2026-10-16 capture.

## 7. Cleanup and side effects

- API process stopped. `127.0.0.1:8766` and `:8767` were not listening afterward.
- Production sqlite SHA-256 and size match the pre-check value. WAL and SHM hashes match the pre-check sidecars.
- Production task Last run, result, missed count, and next run were unchanged at 00:23.
- Temporary task `AI-OM-LAN121-TEST-20261016` is absent. Marker file was never created.
- Isolate display scrub touched only `temp/lan121-phase4-20261015/isolate`. Production html, xlsx, raw, and data were not rewritten.
- The Task Scheduler operational log was not enabled. No Node/npm install. No system-update or reboot-policy change.
- No production task was running at the start or at the end, so no test was aborted for that reason.

## 8. Open items

- 2026-10-15 remains Basic-only. Do not backfill it.
- Miss mechanism for the daily trigger plus a late interactive logon is **PARTIALLY CONFIRMED**. The serial recovery that would be safe to run is **NOT VERIFIED** and is not deployed.
- dev-05 root cause is **UNRESOLVED** in this pass. Section 10 assigns it from stored raw after the 02:30 batch.
- Numeric health score is an API field and an exported-HTML label. The cockpit home shows the date, the status chip, and the status distribution.
- Local `main` is ahead of `origin/main` by `d8163b8`, and the worktree has untracked `.factory/` and `droid-wiki/`. This documentation update was left uncommitted because the worktree is not a clean `main`. `origin/main` did not move on fetch.

Suggested later tickets, not filed by this pass:

- One serial recovery entry with a lock and predecessor checks, plus the acceptance run in section 5. Do not enable catch-up on all four daily triggers.
- Optional: enable the Task Scheduler operational log before the next maintenance window so a future miss has an engine event. That is a logging change, not a task-definition change, and it needs its own approval.
- dev-05: the low-risk log fields in section 6, collected on the next natural failure. No timeout change in that ticket's first step.

## 9. Final judgment

**CONDITIONAL PASS.** Cockpit HTTP and the rendered pages for 2026-10-14 pass on an isolated copy. The 2026-10-15 miss is documented and was not repaired. The smoke test did not start, and it does not stand in for the reboot case. This pass does not identify the dev-05 timeout. Section 10 does, from stored raw, after the check window. LAN-121 stays open and In Review.

## 10. Addendum — dev-05 cause, after the 2026-10-16 batch

Written after sections 1–9. No new SSH session, no task edit, no production-data rewrite, no code change. The 2026-10-13 and 2026-10-14 partials were not re-collected.

The scheduled chain ran on its own after the 00:23 check:

| Task | Window | Exit | Result |
| --- | --- | --- | --- |
| basic | 02:30:01–02:39:09 | 1 | 21/22. The only failure is dev-05 |
| standard | 03:30:01–03:33:22 | 0 | 22/22, including dev-05 |
| report | 04:00:01–04:00:03 | 0 | health 18, `CRITICAL`, 13 risk rows, 10 risk devices |
| registration | 04:15:01–04:15:02 | 0 | index rebuilt by the existing wrapper |

dev-05 is again P0 `collect_fail` and P1 `backup_missing`. The basic log printed one ed25519 signature exception while starting dev-03. That device's commands then completed. The batch failure list contains only dev-05.

`show running-config` partials for 2026-10-13, 2026-10-14, and 2026-10-16 share one trailer. After `--More(CTRL+C break)--` there are 595 bytes, and those 595 bytes have the same SHA-256 (`1bad896dda242f6d` is the recorded prefix). The bytes are 24 backspaces, 24 spaces, 24 backspaces, then the angle-bracket prompt padded out to the PTY width of 200, then one 200-space line and 119 spaces. Twenty-four columns is the More token plus the spaces on either side of it. Each failure buffer also contains 48 earlier backspace runs of length 24. Those earlier More tokens are already gone, so page-continue did run for the body.

`_paging_more_span` searches only the last 512 bytes and accepts a More token only at the tail. This token ends 595 bytes before the buffer end, so the function does not ask for the next page. The same function does ask for the next page when the buffer is cut at the token. `_looks_like_prompt` returns false because the last non-empty line still contains the More text. Backspaces are not applied before that test. Applying them makes `_looks_like_prompt` and `_is_prompt_line` true, and the More token is gone.

The 2026-10-15 file is the cleaned success output. It has no More token and no backspaces, so it cannot show this trailer. That command finished in about 11 seconds.

The idle timeout is the reader missing a finished DPtech prompt. The device had already erased the pager line and drawn the shell prompt. The other six basic commands on the failure days succeeded. No timeout, paging, or command-table change is applied here. Missed-window catch-up remains unverified. LAN-121 stays open.

## 11. Reader fix after this addendum

Section 10 recorded the cause and did not change code. A later change renders the terminal
screen before the pager and prompt checks (`_terminal_visible` in `src/aion/ssh/client.py`).
Backspace moves the cursor, and later characters overwrite, so the 595-byte erase-and-redraw
sequence is a finished prompt and not an active pager. A marker that is still the visible tail
still gets one page-continue space. Chunks already queued are read before that decision.

The regression is `tests/test_lan121_pager.py`. It does not open a device session. This note
does not claim a live dev-05 success. The next natural basic collection is the device check.
Missed-window catch-up is still unverified. LAN-121 stays open.
