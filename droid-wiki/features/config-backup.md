# Config backup

Active contributors: LanPZ, Lan-io

## Purpose

During basic collection the platform saves each device's running configuration to a file. The daily analysis then compares today's file with the last earlier one and shows whether the config changed. Changes are visible only. They do not add a risk row or change the score. Rules live in `docs/reporting.md` under "配置备份连续性". For the scoring side see [Risk detection](risk-detection.md).

## Key abstractions

| Term | Meaning |
| --- | --- |
| Backup file | `backups/YYYY-MM-DD/<device-id>.cfg`, written at collection time. Not committed to git. |
| `config_backup.json` | Per-device record in the data directory: `collected`, `raw_path`, `bytes`, `backup_path`. |
| Backed up | `config_backup.collected=true`, or a non-empty cfg for that day. |
| `backup_status` | One of `present`, `missing_today`, `unchanged`, `changed` (plus `not_applicable`). |
| Normalization | Removing dump noise before comparing two cfg files. |
| `backup_change_summary` | One short line, never a full diff. |

## How it works

### Capture

Only the basic profile writes backups (`write_config_backup=True` in `src/aion/collect.py`; standard sets it to `False`). When the `current_configuration` command succeeds with non-blank output, the output is written to `backups/YYYY-MM-DD/<device-id>.cfg`, next to the raw output under `raw/`. A failed command (SSH error, rejected output) never writes a backup. The basic profile is frozen, so no commands are added for this. See `docs/profiles.md`.

After the commands run, `config_backup.json` records `collected` (command ok), the raw path, byte count, and `backup_path` when the cfg file exists.

### What counts as backed up

A device is backed up for the day when either holds:

- `config_backup.collected=true` in its JSON, or
- the day's `backups/YYYY-MM-DD/<device-id>.cfg` exists and is non-empty.

A standard-only data directory is not reported as missing if the cfg is on disk. Inventory rows that were never attempted and have no device directory are skipped.

### Continuity comparison

For each applicable device, `src/aion/analysis/backup_continuity.py` finds the previous backup day: the newest earlier `YYYY-MM-DD` directory under `backups/` that has a non-empty cfg for this device. Empty files and directories not named as dates are ignored.

Decision order:

1. Not applicable: status `not_applicable`, shown as a dash.
2. Not backed up today: `missing_today`.
3. No readable cfg today, or no previous cfg: `present`.
4. Raw texts equal: `unchanged`.
5. Normalized texts equal: `unchanged`.
6. Otherwise: `changed`, with a summary.

### Normalization

Before comparing, each line is processed so that routine dump noise does not look like a change:

- Banner and header commands (`header login|shell|information|motd`, `banner ...`, `motd ...`) are dropped.
- Inline timestamps are stripped: ISO and slash dates, month-name dates, weekday names, `CST/UTC/GMT/HKT`, and bare `HH:MM:SS`. MAC-style colon groups are not touched.
- Lines left empty, and lines made only of `!`, are dropped.
- Secrets are replaced with `<CIPHER>`: Huawei `%^%#...%^%#` blocks, `$c$`/`$h$`/`$1$` style strings, values after `cipher` or `encrypted`, and the value after `password N`.

Real command additions or removals survive and count as `changed`.

### Status labels

| `backup_status` | Display | Meaning |
| --- | --- | --- |
| `present` | 有备份 | Backed up today. No earlier cfg to compare, or only JSON without a cfg |
| `missing_today` | 缺当日 | Applicable but not backed up today |
| `unchanged` | 与上次相同 | Same as the previous backup day after normalization |
| `changed` | 有变更 | Real difference remains |
| `not_applicable` | — | No backup expected |

### Change summary

`backup_change_summary` has the form `较 YYYY-MM-DD：+A/-R 行；<snippet>`. It counts added and removed normalized lines against the previous backup day and adds one clipped line as an example. The snippet is at most 40 characters and the whole text at most 80. No full diff is stored in `analysis.json`.

### Interaction with backup_missing risks

A missing backup still produces the existing `backup_missing` risk:

| Device | Level | Deduction |
| --- | --- | --- |
| Core or critical | P1 | 6 |
| Other | P3 | 2 |

Continuity never changes these numbers. A `changed` status adds no risk row and no deduction. The comparison runs inside `backup_continuity`, not in `risk_engine`.

### Where you see it

- HTML "巡检设备一览": backup column with the Chinese label above.
- `reports/YYYY-MM-DD/registration.xlsx`: the "配置备份" column reads the same `inspected[]` fields. Missing-today stays red. Only when no `analysis.json` exists does it fall back to the older yes/no value. See [Registration](../systems/registration.md).
- The report text mentions backup coverage in one sentence under the day's results. There is no separate backup section or chart. See [Report rendering](../systems/report.md).

## Integration points

- Written by `src/aion/collect.py` during the basic profile.
- Read by `src/aion/analysis/load_day.py` (presence) and `src/aion/analysis/backup_continuity.py` (status).
- Fields land in `inspected[]` of `analysis.json`. See [Data contract](../primitives/data-contract.md) and [Analysis pipeline](../systems/analysis/index.md).
- Paths come from `aion.paths.backups_device_file`.

## Entry points for modification

- Add a noise pattern: edit the regexes or `normalize_backup_text` in `src/aion/analysis/backup_continuity.py`, and add a fixture pair that shows the old false change.
- Change labels: `STATUS_LABELS` in the same file. Check the HTML template and registration column for hard-coded text.
- Change when a backup is written: the config branch in `src/aion/collect.py`. Keep the rule that failed output never reaches `backups/`.
- Do not store full diffs, and do not link status to deductions without updating `docs/reporting.md`.

## Key source files

| Path | Role |
| --- | --- |
| `src/aion/collect.py` | Writes cfg and `config_backup.json` |
| `src/aion/analysis/backup_continuity.py` | Normalization, previous-day lookup, status, summary |
| `src/aion/analysis/risk_engine.py` | `backup_missing` deductions |
| `docs/reporting.md` | Authoritative rules |
| `src/aion/paths.py` | `backups_device_file` path helper |
