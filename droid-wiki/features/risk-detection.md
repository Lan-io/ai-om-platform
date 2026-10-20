# Risk detection and health scoring

Active contributors: LanPZ, Lan-io

## Purpose

Each day the platform turns collected device data into a short list of risks and one health score per run. This page explains what raises a risk, how much it costs, and where you see it. The rules are authoritative in `docs/reporting.md` (section "风险规则" and "计分"). The code that applies them is covered in [Analysis pipeline](../systems/analysis/index.md).

Everything runs offline. No model is called at runtime.

## Key abstractions

| Term | Meaning |
| --- | --- |
| Risk row | One finding in `risks[]` of `reports/YYYY-MM-DD/analysis.json`, with level, code, deduction, hostname, management address and advice. |
| P0 to P3 | Severity levels. P0 is the worst. |
| Deduction | Points removed from 100 for one risk row. |
| `health_score` | 100 minus all deductions, clamped to 0-100. |
| `risk_level` | `CRITICAL`, `HIGH`, `MEDIUM` or `LOW`, derived from the worst level present. |
| Parse warning | A data-quality hint. It never deducts. |
| Trend label | New, persisting ("历史未恢复" / "连续 N 天") or resolved ("今日消失"). |

## How it works

### What fires

The table follows `docs/reporting.md`. "Core or critical" means `role=core` or `tags` contains `critical` in `docs/device-inventory.json`.

| Level | Condition | Deduction |
| --- | --- | --- |
| P0 | Any batch has `status=fail` on a core or critical device | 20 |
| P1 | Any other collection failure | 8 |
| P1 | Chassis or power fault (ERROR alarm) | 8 |
| P1 | Environment table shows a power or fan state containing Fault, Fail, Abnormal or Error. Absent is not counted. If the device already has a "power fault" alarm, the power item is not counted twice | 8 |
| P1 | Optical module failure (Critical) | 6 |
| P1 | Config backup missing on a core or critical device | 6 |
| P2 | Unplanned port down, or low optical RX | 3 |
| P2 | CPU or memory at or above the P2 threshold (default 90), or `temperature.abnormal > 0` | 5 |
| P3 | Half-duplex on a non-access device, empty power slot (INFO), other Warning or INFO alarms | 1 |
| P3 | CPU or memory at or above the P3 threshold (default 80) but below P2, or NTP not synchronized | 2 |
| P3 | Config backup missing on a non-critical device | 2 |

Thresholds can be overridden in `config/settings.yaml` under `thresholds:`. Changing them does not recompute JSON already on disk.

The old rule "any active alarm makes P1 and costs 10" is dead. Alarms are scored by their own level and type.

### Planned and ignored conditions

These never create a risk:

- Ports with `PortDownReason=SHUTDOWN`. Down, module removed and module failed on that port are all ignored.
- Empty optical slots (`optical module is removed`, `TRANSCEIVER_OFFLINE`).
- Half-duplex on `role=access` devices. Other roles still count.
- INFO `Power N is absent`. It is a spare slot. Only a faulty or ERROR power unit counts.

Backups count as present when `config_backup.collected=true` or the day's `backups/YYYY-MM-DD/<device-id>.cfg` is non-empty. See [Config backup](config-backup.md).

### Merge rules

- Same device, same risk type: one row, one deduction. Level and deduction come from the heaviest alarm in the group, not the first.
- Same device, same port, several up/down events in one day: one row, one deduction, text reads "当日 N 次 up/down".
- Same device, several ports: still one row and one deduction. The sentence states the port count and the summed event count, then up to four `name×count` labels. The first port's count is not the group total.
- Different problems on one device stay as separate rows. Rows sort by P0 to P3, then hostname.

Note: `docs/reporting.md` says both "not merged" (in the report-structure part) and "merged by type" (in the alarm part). The second is the scoring rule described here.

### Health score and level

- `health_score = 100 - sum(deduction)`, clamped to 0-100.
- Any P0: `CRITICAL`. Else any P1: `HIGH`. Else any P2: `MEDIUM`. Else `LOW`, which includes P3-only days and days with no risk.

### Parse warnings

Parse warnings flag data the platform could not trust: damaged JSON, missing key files, all log timestamps unparsable, `environment_unparsed`, or `command_failed` for a section such as alarms or NTP. They never deduct and do not enter the score.

Where you see them: the HTML lists them as P3-style hints, and the registration workbook has a separate "解析提示" column (yellow when filled). A device with only parse warnings gets outcome `parse_warning`, shown as "解析待确认". Outcomes `ok`, `parse_warning` and `risk` are mutually exclusive.

### Cross-day trend labels

The report compares today with yesterday's `reports/YYYY-MM-DD/analysis.json`. Matching uses device plus risk `code`. Port risks also use the normalized port name.

| Label | Meaning |
| --- | --- |
| 新增 | In today's report, not in yesterday's |
| 历史未恢复 / 连续 N 天 | In both. `consecutive_days` is yesterday's value plus 1, or 2 if yesterday had none |
| 今日消失 | In yesterday's report, not today's |

If yesterday's file is missing or damaged, `trend.available=false` and the report is still written. Age comes from the report chain on the collection machine, never from the device clock. A device alarm time, if parsable, is shown only as "设备记录时间". When NTP is unsynchronized, that time is hidden and the HTML says the clock is unreliable. Trend labels do not change deductions.

### Recommendations

Every recommendation names the device hostname and its management address. Impact and advice text are fixed per alarm type. Sources are `alarms.active_sample` and `recent_log_events` (last 24 hours, newest first, up to 200 lines).

### Where you see it

| Surface | What it shows |
| --- | --- |
| `reports/YYYY-MM-DD/daily_inspection.html` | Outcome charts, device overview, trend section, risk table with trend column, alarm text with deductions. See [Report rendering](../systems/report.md) |
| `reports/YYYY-MM-DD/registration.xlsx` | Per-device risk and exception summary, backup column, parse-warning column. See [Registration](../systems/registration.md) |
| Cockpit day view | Read-only view over the same `analysis.json` |
| `reports/YYYY-MM-DD/analysis.json` | Machine-readable result. Fields are described in [Data contract](../primitives/data-contract.md) |

## Integration points

- Input: JSON under `data/YYYY-MM-DD/` and `backups/`, plus inventory role and tags.
- Output: `analysis.json`, consumed by report rendering, registration and the cockpit index.
- Backup status feeds `backup_missing` risks. Continuity labels do not.

## Entry points for modification

- Change a deduction or level: `src/aion/analysis/risk_engine.py`, then update `docs/reporting.md` and its tests.
- Add or change an alarm filter: `src/aion/analysis/alarm_text.py` and the filters in `src/aion/analysis/risk_engine.py`. Do not widen the whitelist without a fixture.
- Change trend or age logic: `src/aion/analysis/day_trends.py`, `src/aion/analysis/risk_age.py`.
- Thresholds: `config/settings.yaml`, with defaults in `config/settings.example.yaml`.
- Do not restore `active_count > 0 -> P1`. Do not change P0-P3 meaning.

## Key source files

| Path | Role |
| --- | --- |
| `docs/reporting.md` | Authoritative rules |
| `src/aion/analysis/load_day.py` | Loads one day of data |
| `src/aion/analysis/risk_engine.py` | Risk rows, deductions, score, level |
| `src/aion/analysis/alarm_text.py` | Alarm impact and advice text |
| `src/aion/analysis/day_trends.py` | New, persisting, resolved classification |
| `src/aion/analysis/risk_age.py` | `consecutive_days` |
| `src/aion/analysis/backup_continuity.py` | Backup status and change summary |
