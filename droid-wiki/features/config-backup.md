# Config backup

## Purpose

During basic collection the platform saves each device's running configuration. Analysis then compares it with the previous backup and labels the change. A change is visible information only: it adds no risk and no deduction. A *missing* backup does deduct. Rules: `docs/reporting.md` (配置备份连续性).

## Capture

- Only the basic profile writes backups. When the config command (`display current-configuration` / `show running-config`) succeeds with non-blank output, the text goes to `backups/YYYY-MM-DD/<device-id>.cfg`.
- A failed command (SSH error, idle timeout, CLI reject) never writes a backup, so a partial config is never kept as a good one.
- `data/YYYY-MM-DD/<id>/config_backup.json` records `collected`, `raw_path`, `bytes` and `backup_path`.
- A device counts as backed up when `collected` is true **or** the day's `.cfg` exists and is non-empty.

## Change status

`backup_continuity.py` compares today's `.cfg` with the newest earlier non-empty one, after normalising both sides (banners, inline timestamps and re-encoded secrets are removed). Details of the normalisation: [Trends, age and backup](../systems/analysis/trends.md#backup-continuity).

| `backup_status` | Label | Meaning |
| --- | --- | --- |
| `present` | 有备份 | Backed up today; nothing earlier to compare, or today's file unreadable |
| `missing_today` | 缺当日 | Expected but not backed up |
| `unchanged` | 与上次相同 | Equal to the previous backup after normalisation |
| `changed` | 有变更 | Real difference; `backup_change_summary` like `较 YYYY-MM-DD：+A/-R 行；<first changed line>` (≤ 80 chars, never a full diff) |
| `not_applicable` | — | No backup expected (device not attempted) |

## Scoring

| Device | `backup_missing` | Deduction |
| --- | --- | ---: |
| Core or critical | P1 | 6 |
| Other | P3 | 2 |

`changed` never adds a row. The counts appear as `counts.backup_missing` and `counts.backup_changed`.

## Where it shows

- Report "巡检设备一览" backup column and one sentence in the day summary.
- Register column 配置备份: red for 缺当日, green for 有备份 / 与上次相同, bold for 有变更.
- Cockpit backup summary and device detail.

Backups are runtime data: kept 180 days by default ([Data retention](data-retention.md)), never committed, and not backed up by any tool in this repo.
