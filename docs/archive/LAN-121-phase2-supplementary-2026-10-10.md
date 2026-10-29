# LAN-121 Phase 2 Supplementary Validation Report

- Report time: 2026-10-10 23:40 +08:00 (China Standard Time)
- Machine: office collector `GOD-WORK`, repo and data root `D:\ai-om-platform` (`AION_DATA_ROOT` unset)
- HEAD: `27c8f92e8a7ccc6d005fd766e2334d5875818c62` (`Merge pull request #53 from Lan-io/fix/LAN-124`)
- LAN-123 commit `e6ab7b8` is an ancestor of HEAD
- Redaction: hostnames, management addresses, and key material are omitted. Devices are inventory ids.

## 1. Verdict

**CONDITIONAL PASS**

The serial production chain on this commit completed and the artifacts agree: Basic, Standard, the daily report, registration, the SQLite index, the cockpit API, and the rendered cockpit page for the fan-fault devices. The two Phase 2 failures (dev-14/dev-15 fan `State : Fault` shown as healthy, Huawei Eth-Trunk rows added into `error_in_sum`) are fixed on this run's raw output.

This is not an unqualified PASS. Missed-window Task Scheduler catch-up was not exercised, and it is not claimed fixed. LAN-121 is not closed by this report.

## 2. Execution scope

| Item | Value |
| --- | --- |
| Worktree at start | clean `main`, even with `origin/main` |
| Tests before collection | `.venv\Scripts\python.exe -m unittest discover -s tests` → 483 tests, OK, 5.319s |
| Types before collection | `.venv\Scripts\pyright.exe src tests` → 0 errors, 0 warnings, 0 informations (pyright 1.1.411) |
| Inventory | 22 enabled devices, all present in both summaries |
| Order used | basic → standard → report → registration (index rebuild is the last step of the registration wrapper) |
| Basis | `docs/conventions.md` Windows daily wrappers and `docs/ops-windows-*-schedule.md` |
| Entries | `scripts/run_basic_all.ps1`, `scripts/run_standard_all.ps1`, `scripts/run_report_daily.ps1`, `scripts/run_registration_daily.ps1` |
| Not used | `Start-ScheduledTask`. The four tasks were left Ready and were not edited |

Each later stage started only after the previous wrapper exited 0 and its summary or analysis timestamps matched this run. No required command failed (`[cmd] FAIL (required)` = 0 on both profiles). Optional CLI rejects remained optional. No `system-view`, `configure`, `save`, `reset`, `reboot`, or `write` command was sent (141 basic command lines, 276 standard command lines).

## 3. Stage results

| Stage | Start | End | Exit | Evidence | Result |
| --- | --- | --- | --- | --- | --- |
| Basic | 2026-10-10 23:20:01 | 23:24:04 | 0 | `logs/basic-all-2026-10-10.log` (appended), `data/2026-10-10/summary_basic.json` | 22/22/22 succeeded, 0 failed, 0 skipped |
| Standard | 23:24:24 | 23:27:45 | 0 | `logs/standard-all-2026-10-10.log`, `summary_standard.json` | 22/22/22 succeeded, 0 failed, 0 skipped. `started_at` is after Basic `finished_at` |
| Report | 23:28:03 | 23:28:04 | 0 | `logs/report-daily-2026-10-10.log`, `reports/2026-10-10/analysis.json`, `daily_inspection.html` | `profiles.basic.started_at` = `2026-10-10 23:20:02`, `profiles.standard.started_at` = `2026-10-10 23:24:25` |
| Registration + index | 23:28:12 | 23:28:12 | 0 | `logs/registration-2026-10-10.log`, `registration.xlsx`, `data/cockpit.sqlite` | 22 data rows; sheet date `2026-10-10`; index `days=1 2026-10-10` for the rebuild, 59 `day_index` rows kept |
| Cockpit API | after 23:28 | stopped after reads | n/a | `serve_cockpit_api.py --port 8766` on `127.0.0.1` only | `/api/day`, `/api/overview`, `/api/history`, `/api/device/dev-14`, exports HTTP 200 |
| Cockpit page | same process | — | n/a | headless Chrome DOM of `/`, `/day`, `/device/dev-14` | Home shows health `50`, inventory `22`, and dev-14/dev-15. Device page shows `风扇故障` / `环境表` and the temperature unparsed warning |

Summary hashes (SHA-256):

| File | SHA-256 |
| --- | --- |
| `data/2026-10-10/summary_basic.json` | `ac4351429fd2d36a0f3a445c19542a465f9be04ccc72e3f2a7e39c607461cda4` |
| `data/2026-10-10/summary_standard.json` | `7f5cd175f6df407a2a1d04d945f8b9051971c1148770a937106fbce27ec69c53` |
| `reports/2026-10-10/analysis.json` | `ba649bcde8ec3151a7a61b42d829604d665f7e859c3fd35ec1ec99fc740249a0` |
| `reports/2026-10-10/daily_inspection.html` | `f137af30e6ec8c1bd26e82bd5a545282b119eeacd5e1054727cfb590260a4ddb` |
| `reports/2026-10-10/registration.xlsx` | `16b607c931c6e5784cf89687bc6ed305597ab4cf7ea2dfb3a6de652ff40fd18a` |
| `data/cockpit.sqlite` | `0b726e1b24aca8ead62929d4e243f0c1a872846576d8f54909de6a05d9f1758f` |

## 4. End-to-end consistency

This round is one batch. Basic finished at 23:24:04. Standard started at 23:24:24. The report records those same `started_at` values. Registration then rebuilt only today. `day_index` for `2026-10-10` is one row: `basic_succeeded=22`, `standard_succeeded=22`, `inspected_count=22`, `analysis_health_score=50`, `analysis_risk_level=HIGH`, `high_risk_count=6`, `risk_total=6`, `rebuilt_at=2026-10-10 23:28:12`.

`risk_total` is the count of devices that have a P0–P3 rollup (`len(high_ids | info_ids)` in `src/aion/cockpit/index.py`), not the number of risk rows. Analysis has 9 risk rows on 6 devices. The index stores 6. Per-device risk `code` lists in `device_index` match `analysis.json`.

Health is `100 - sum(deduction)` = `100 - 50` = 50. `counts`: inspected 22, ok 12, risk devices 6, parse-warning devices 4, fail 0. Outcomes are mutually exclusive and sum to 22.

Reparse of this run's raw through the current plugins matches the files that profile writes: basic `identity` / `resources` / `interfaces` 66/66, standard `stack` / `environment` / `alarms` / `clock` 88/88. Comparing one profile's parse to the other profile's files is not a valid check; those files are written by different profiles.

Registration has 22 device rows. The `风险` cell matches the worst severity in `analysis.json` for every device (no mismatches). Every device with an `environment_unparsed` warning has a non-empty `解析提示`, and no hint exists without a warning.

`/api/day?date=2026-10-10` returns 22 devices. Risk codes match analysis for every device, including dev-14 and dev-15 `env_fan_fault` and dev-07 `alarm_chassis_fail`, `alarm_optical_invalid`, `alarm_optical_rx_low`, `alarm_port_down`. `status_counts` is healthy 12, warning 6, parse_warning 4. Overview health is 50 and `analysis_risk_level` is `HIGH`. Export HTML contains `风扇故障`. Export xlsx is the same workbook size as the file on disk (9967 bytes).

The rendered device page for dev-14 shows `风扇故障`, `环境表`, `中风险`, and the temperature sentence `温度命令有输出……不得当作正常`. It does not show that device as `正常`.

## 5. Anomalies and side effects

No device failed or was skipped. No required command failed. Optional failures were CLI rejects (`Unrecognized command`, and one `Too many parameters`).

**dev-07 standard:** `display temperature all` logged `Error:Too many parameters found at '^' position.` and the wrapper marked it `FAIL (optional)`, not a false success. That is the LAN-124 CLI-reject phrase on a live device.

**Fan fault, previously a false healthy.** Both dev-14 and dev-15 `raw/2026-10-10/<id>/display_fan.txt` are the same 49-byte payload (SHA-256 `6dd70f64a30fc67642701fc16870324fc089a80b19c6de8fe205761b2a142967`):

```text
 Slot 1
      FAN    1
      State    : Fault
```

`environment.json` has `fans.count=1`, `fans.source=fan`, item id `FAN1`, state `Fault`. Analysis has `env_fan_fault` P1 deduction 8 for each device. The API `risk_level` is `P1`. The page shows the fan fault. The morning report had both devices as `outcome=ok` with no fan risk.

**Eth-Trunk error sums.** Independent column sums of `display_interface_brief.txt` match stored `error_in_sum` / `error_out_sum` on all 11 Huawei devices, and those stored sums exclude `Eth-Trunk*` rows. dev-02: trunk in-errors 450, member in-errors 2397, stored 2397. The morning stored value was 2847, which is 2397+450. dev-21: morning 214 = members 128 + trunk 86; stored is now 128.

**Parse warnings.** 14 `environment_unparsed` warnings on dev-06, dev-07, dev-14, dev-15, dev-16, dev-17, dev-18, dev-19. Four of those devices have no risk row (dev-16 through dev-19) and are `parse_warning`, not `ok`. Devices that also have risks keep `outcome=risk`. No deduction is added for the warning. The morning report had `parse_warnings: []`.

**Live alarm churn, not a dropped parser path.** `alarm_text.py` did not change between the morning code and HEAD. Five morning `alarm_port_down` rows are absent now because those interface names are gone from the new log sample: dev-01 `GigabitEthernet0/0/1`, dev-08 `GigabitEthernet0/0/40`, dev-10 `GigabitEthernet0/0/8`, dev-12 `GigabitEthernet0/0/38`, dev-20 `GigabitEthernet0/0/45`. dev-11 and dev-13 still have `port_down` in the new sample and still have the risk. dev-07 gained one `optical_rx_low` log line and a new P2/3 row. Active-alarm `max_severity` on dev-07 is still `CRITICAL`.

**Not observed on this run.** No PSU state `Abnormal` (states seen: Normal 18, Absent 2, Supply 4, NotSupply 4, `-` 4). Temperature max is 55°C, so the 70°C risk row did not fire. No Huawei brief was missing the `inErrors`/`outErrors` header. Those cases stay on unit tests only.

**Label gap, already listed as F-9.** The day API level is `HIGH`. The dev-14 page's visible device chip is `中风险` while `risk_level` in the API is `P1`. The home page text contains both `高风险` and `中风险`. The P1 row is present. It is not displayed as healthy.

**Side effects of this rerun.** Today's `raw/`, `data/`, `reports/`, and `backups/2026-10-10` were replaced. The four logs were appended, not truncated. `day_index` still has 59 days; today was replaced in place (one row). Read/write of the WAL database left `data/cockpit.sqlite-wal` and `data/cockpit.sqlite-shm` in place. The cockpit process was started for the read and then stopped; no `python.exe` remained. No code, settings, inventory, or scheduled task was modified.

## 6. Scheduler catch-up

**未验证. Not a Section G proof item. Not claimed fixed.**

LAN-121 Section G requires the live chain (tests, Basic, Standard, report, registration, index, cockpit) and no systematic parser or consistency failure. Section A required confirming that the four jobs would not catch up together during the acceptance run. At 23:17, before this run, all four tasks were `Ready`, `LastTaskResult=0`, `StartWhenAvailable=True`, next runs `2026-10-11` 02:30 / 03:30 / 04:00 / 04:15. No collector process was running. This run did not overlap itself: 23:20:01–23:24:04, 23:24:24–23:27:45, 23:28:03–23:28:04, 23:28:12–23:28:12.

A manual serial run does not show what Windows does when a missed window makes all four tasks due at once. The 2026-10-08 catch-up, already recorded on the ticket, started them together. The wrappers still have no lock. This report does not simulate an outage and does not change the tasks.

## 7. Comparison with the 2026-10-10 morning evidence

The morning scheduled chain (02:30 / 03:30 / 04:00 / 04:15, all exit 0, 22/22) was copied before this rerun: 694 files under `temp/lan121-phase2-supp/morning-20261010/`. Manifest SHA-256 `201b0ed8528bc8cfa809544bfc71b74759447b6e468f1509389aade09c1399eb`. That tree is gitignored. Hashes were rechecked after the unit tests and still matched. The morning run predates the LAN-124 merge (17:31 +08:00).

| Item | Morning | This run |
| --- | --- | --- |
| Health | 54 (deduction 46) | 50 (deduction 50) |
| Risk rows | 11 | 9 |
| Parse warnings | 0 | 14 |
| dev-14 / dev-15 | `ok`, no fan risk | `env_fan_fault` P1/8 each |
| dev-02 `error_in_sum` | 2847 (members + trunks) | 2397 (members only) |
| Removed risks | — | `alarm_port_down` on dev-01, dev-08, dev-10, dev-12, dev-20 |
| Added besides the fans | — | dev-07 `alarm_optical_rx_low` P2/3 |

Deduction bridge: morning 46, minus five port-down rows (15), plus two fan faults (16), plus one rx-low row (3) = 50. The isolated LAN-124 replay of the morning raw predicted 38 because it kept the morning alarms and only added the fan faults (54-16). This rerun also collected a new log buffer, so 38 was not the expected live score.

## 8. LAN-121 recommendation

**暂不验收.** Do not close LAN-121 on this evidence alone.

The collection-to-cockpit chain on `27c8f92` meets the live checks in Section G, including the two items that failed the read-only Phase 2 pass. The missed-window catch-up is still unverified. Closing the ticket would read as if that risk were accepted or fixed. It is neither.

## 9. Evidence index

| What | Where |
| --- | --- |
| Morning copy and manifest | `temp/lan121-phase2-supp/morning-20261010/`, `temp/lan121-phase2-supp/morning-manifest.sha256` |
| Morning redacted digest | `temp/lan121-phase2-supp/morning-digest.json` |
| Chain check JSON | `temp/lan121-phase2-supp/chain-check.json` |
| API check JSON | `temp/lan121-phase2-supp/api-check.json` |
| Rendered cockpit DOM | `temp/lan121-phase2-supp/ui/home.html`, `day.html`, `dev14.html` |
| This run's logs | appended `logs/{basic-all,standard-all,report-daily,registration}-2026-10-10.log` |
| Precheck note | `temp/lan121-phase2-supp/precheck.txt` (483 tests, pyright 0, basic log offset 12424) |

`temp/` is gitignored. The hashes in Section 3 identify the production artifacts this report describes.
