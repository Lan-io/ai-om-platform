# Trends and backup

Active contributors: LanPZ, Lan-io

## Purpose

Three modules add cross-day context to a day's analysis without changing any score: `src/aion/analysis/day_trends.py` (new, continuing, resolved), `src/aion/analysis/risk_age.py` (age labels and device clock handling) and `src/aion/analysis/backup_continuity.py` (backup change status). The scoring is on the [risk engine page](risk-engine.md). The overview is on the [analysis index](index.md).

## Key abstractions

| Name | Role |
| --- | --- |
| `RiskKey` | `(device_id, code, port)` tuple. Port is empty for non-port risks |
| `STATUS_NEW`, `STATUS_CONTINUING`, `STATUS_RESOLVED` | Labels: 新增, 历史未恢复, 今日消失 |
| `consecutive_days` | Number of days a risk has been present, taken from the report chain |
| `CLOCK_UNRELIABLE_NOTE` | Text shown when a device's NTP is not synced |
| `STATUS_*` in backup module | `missing_today`, `present`, `unchanged`, `changed`, `not_applicable` |

## How it works

### Trend classification

`apply_day_trends` loads `reports/<day-1>/analysis.json` through `load_previous_analysis`. If the file is missing, unreadable or not an object, it writes an empty trend with `available = false` and returns.

Otherwise it indexes yesterday's risks by key. `risk_keys` gives one key per port for these codes: `alarm_port_down`, `alarm_optical_remove`, `alarm_optical_invalid`, `alarm_optical_rx_low`, `alarm_half_duplex`. Ports are normalized with `normalize_ifname`. All other risks use an empty port. One merged risk row can therefore carry several keys.

For each of today's rows, each key is looked up in yesterday's index:

- Not found: the key is `new`, `consecutive_days = 1`.
- Found: the key is `continuing`. `_consecutive_days` returns yesterday's value plus 1. If yesterday's row has no usable value (missing, bool, non-integer or below 1) it returns 2.

If any key of a row is continuing, the row is marked continuing and takes the maximum value. Otherwise it is new with 1. Yesterday's keys that are absent today become `resolved` entries, with no `consecutive_days`. Each trend list is sorted by severity, hostname, code and port. `trend.counts` holds the three totals.

An `alarm_port_down` trend row does not copy the group `problem`. Its text names only that row's port and the matching `port_repeats` count. When a multi-port row has no per-port count, the text says the count is in the detail and does not keep a number from the group sentence. A one-port legacy sentence that names no other port is left as written.

Age comes only from this chain of daily reports. It does not come from device timestamps and does not depend on NTP. The user-facing wording is in `docs/reporting.md` and [risk detection](../../features/risk-detection.md).

### Resource deltas

`_resource_rows` compares today's CPU and memory with yesterday's. Yesterday's values come from the `inspected` roster, with `top_cpu` and `top_memory` as fallbacks. The delta is `round(today - previous, 1)` in percentage points, or `None` if either side is missing. It writes `cpu_delta` and `memory_delta` on each roster row, and adds a `trend.resources` row when at least one delta exists. Rows are sorted by hostname.

### Risk age and device clock

`apply_risk_age` runs after trends. It sets `clock_unreliable` on every roster row, risk, alarm line and trend row. A device is unreliable when it has an `ntp_unsync` risk or is in the `ntp_unsync_ids` set passed from `analyze_day`.

- Continuing rows get `trend_label = "历史未恢复"` and `age_label = "连续 N 天"`. New rows get `"新增"`.
- For reliable devices, `parse_device_recorded_time` reads a timestamp from `sample_full`, `sample` or `problem`. It handles ISO text, Huawei `Aug 14 2023 10:22:33+08:00`, H3C `%Aug 14 08:43:20:084 2023` and slash dates. The result is stored as `device_recorded_time` for display. Naive times use the default +08:00 zone.
- For unreliable devices, `device_recorded_time` is removed and `clock_note` is set to the unreliable note.
- `first_seen` is always popped from risks and trend rows. Device time never decides age or trend status.
- The top-level `clock_unreliable_note` is set when any device is unreliable, otherwise `None`.

An NTP mismatch does not change `consecutive_days`. It only hides the device-recorded time.

### Backup continuity

`apply_backup_continuity` runs inside `load_day`. It lists `backups/YYYY-MM-DD` directories older than the day, newest first, then calls `assess_device` per record.

| `backup_status` | Label | Meaning |
| --- | --- | --- |
| `not_applicable` | — | Device not judged for backup |
| `missing_today` | 缺当日 | Applicable, but no collected flag and no `.cfg` on disk |
| `present` | 有备份 | Backup exists, but no readable previous `.cfg` to compare, or today's file could not be read |
| `unchanged` | 与上次相同 | Same as the newest earlier non-empty `.cfg` |
| `changed` | 有变更 | Differs after normalization |

The previous file is the first older day that has a non-empty `<id>.cfg`. Equal raw text is `unchanged` at once. Otherwise both sides go through `normalize_backup_text`, which:

- Drops banner commands (`header login/shell/information/motd`, `banner ...`, `motd ...`), the `Building configuration...` and `Current configuration:` preamble lines, and standalone `!` or blank lines.
- Strips inline wall-clock tokens such as ISO and slash dates, month-name dates, weekdays, `CST/UTC/GMT/HKT` and bare `HH:MM:SS`. MAC-style colon groups are protected by a lookahead.
- Replaces re-encoded secrets with `<CIPHER>`: a whole DPtech `%@%@` token is one `<CIPHER>` and is masked before the timestamp pass (the token can hold weekday or `$n$` slices), then Huawei `%^%#...%^%#`, `$c$`, `$h$` and `$<digit>$` strings, values after `cipher`, `irreversible-cipher` or `encrypted`, and `password <n> <value>`.

Real command additions or removals still count as `changed`. For `changed`, `short_change_summary` records a one-line summary of at most 80 characters, such as `较 2024-05-01：+2/-1 行；<first changed line>`. A full diff is never stored. Backup status is not a score input. Only `backup_missing` is, and it is evaluated in the [risk engine](risk-engine.md). The roster counts changed devices in `counts.backup_changed` and adds a sentence to `backup_summary`. The capture feature is described in [config backup](../../features/config-backup.md).

## Integration points

- `apply_day_trends` and `apply_risk_age` are called at the end of `analyze_day` in `src/aion/analysis/risk_engine.py`.
- Yesterday's report is written by [the report system](../report.md), so a gap in the daily chain resets everything to `new`.
- Path helpers (`daily_analysis_file`, `backups_device_file`) come from `src/aion/paths.py`.

## Entry points for modification

- Add a port-scoped code: add it to `_PORT_CODES` in `src/aion/analysis/day_trends.py`.
- New timestamp format in device text: add a parser to `parse_device_recorded_time`.
- New backup noise pattern: extend `_TIMESTAMP_RE`, the cipher patterns or `_BANNER_CMD_RE`. Add a case to the backup tests first.

## Key source files

| File | Purpose |
| --- | --- |
| `src/aion/analysis/day_trends.py` | Trend classification, deltas |
| `src/aion/analysis/risk_age.py` | Age labels, device clock handling |
| `src/aion/analysis/backup_continuity.py` | Backup normalization and status |
| `src/aion/paths.py` | Report and backup path helpers |
