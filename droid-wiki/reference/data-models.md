# Data models

## Purpose

This page lists the fields of every file the platform writes or derives. Field names come from the writers in `src/aion/collect.py`, `src/aion/analysis/risk_engine.py`, `src/aion/registration/assemble.py` and `src/aion/cockpit/index.py`, and were checked against a real day under `data/2026-10-14/`. The file layout rules are in [Data contract](../primitives/data-contract.md). Readers are described in [Day loading](../systems/analysis/day-loading.md) and [SQLite index](../systems/cockpit/sqlite-index.md).

Layout per day:

```text
raw/YYYY-MM-DD/<device-id>/*.txt
data/YYYY-MM-DD/summary_<profile>.json, summary.json
data/YYYY-MM-DD/<device-id>/meta_<profile>.json, meta.json, <section>.json
reports/YYYY-MM-DD/analysis.json, daily_inspection.html, registration.xlsx
backups/YYYY-MM-DD/<device-id>.cfg
```

## meta_<profile>.json

One per device and profile (`basic`, `standard`). Built by `_build_meta` in `src/aion/collect.py`. `meta.json` is the last-run copy.

| Field | Type | Meaning |
| --- | --- | --- |
| `device_id` | string | Inventory id, for example `dev-01`. |
| `hostname`, `management_ip`, `vendor`, `model` | string | Copied from the inventory entry. |
| `profile` | string | `basic` or `standard`. |
| `collection_date` | string | `YYYY-MM-DD`. |
| `started_at`, `finished_at` | string | Local time, `YYYY-MM-DD HH:MM:SS`. |
| `success` | bool | All required commands succeeded. |
| `error` | string or null | Failure reason, for example `One or more required commands failed`. |
| `ssh_key` | string | Key file name only. |
| `raw_dir`, `data_dir` | string | Absolute paths written at collection time. |
| `commands` | array | One entry per command, below. |

Each `commands[]` entry:

| Field | Type | Meaning |
| --- | --- | --- |
| `name` | string | Profile command key, for example `device`, `irf`. |
| `command` | string | The CLI text sent. |
| `ok` | bool | Command produced usable output without error. |
| `required` | bool | A failed required command fails the profile. |
| `raw_path` | string | Absolute path of the raw text file. |
| `bytes` | int | Size of kept output. |
| `nonblank` | bool | Output had non-blank content. |
| `error` | string or null | Device or session error text. |

## summary_<profile>.json

Batch file written by `_write_batch_summary`. The profile file is the source of truth. `summary.json` only holds the last run.

| Field | Type | Meaning |
| --- | --- | --- |
| `profile` | string | `basic` or `standard`. |
| `mode` | string | Always `all`. |
| `order` | string | Always `inventory-array`. |
| `collection_date` | string | Day. |
| `started_at`, `finished_at` | string | Batch times. |
| `fail_fast` | bool | Whether the batch stops at the first failure. |
| `eligible_count`, `attempted_count`, `succeeded_count`, `failed_count`, `skipped_count`, `not_attempted_count` | int | Batch counters. |
| `success` | bool | Batch result. |
| `devices[]` | array | `device_id`, `hostname`, `vendor`, `management_ip`, `status` (`ok`, `fail`, `skipped`, `not_attempted`), `message`. |

## Per-device section JSONs

Parsers write these next to the meta files. Fields below are from a real H3C device. Vendors may leave fields `null`. See the [parsers](../systems/parsers/index.md) for vendor differences.

### basic profile

| File | Fields |
| --- | --- |
| `identity.json` | `hostname`, `model`, `software_version`, `uptime`, `serial_number`, `serial_numbers[]`. H3C also writes `comware_version`. |
| `resources.json` | `cpu.system_cpu_usage_percent`, `cpu.details[]`, `cpu.raw_summary`; `memory.memory_using_percent`, `memory.total`, `used`, `free`, `raw_summary`, `memory.slots[]` (`total_kb`, `used_kb`, `free_kb`, `free_ratio_percent`, `using_percent`, `raw`). |
| `interfaces.json` | `total`, `up`, `down`, `admin_down`, `other`, `error_in_sum`, `error_out_sum`, `interfaces_sample[]` (`name`, `state`, `line`). |
| `config_backup.json` | `collected` (bool), `raw_path`, `bytes`, `backup_path` (`backups/<day>/<device-id>.cfg`). |

### standard profile

| File | Fields |
| --- | --- |
| `stack.json` | `stack_type` (for example `irf`), `members[]` (`chassis_id`, `role`, `priority`, `irf_port1`, `irf_port2`), `raw_source`. |
| `environment.json` | `power` (`present`, `supplying`, `count`, `items[]` with `chassis`, `id`, `online`, `mode`, `state`, `role`, plus `source`); `fans` (`present`, `count`, `items[]`, `source`); `temperature` (`source`, `count`, `abnormal`, `max_c`, `items[]` with `chassis`, `slot`, `sensor`, `status`, `current_c`, `lower_c`, `upper_c`). `abnormal` counts status `Alarm` and `Warning` only. H3C `AboveUpper` means the four-column upper limit was exceeded and is not a scored abnormal. `inputs` (`power`, `fans`, `temperature`: lists of command names the data came from). |
| `alarms.json` | `active_count`, `max_severity`, `active_sample[]`, `trap_count`, `log_count`, `recent_log_count`, `recent_log_last_24h_count`, `recent_log_sample[]`, `recent_log_events[]`, `time_filter`, `inputs` (`alarms`, `logs`; Huawei also `traps`). H3C adds `alarm_outcome` (`rows`, `empty`, `unevaluated`) and `foreign_commands` (candidates that succeeded but were not an alarm table). |
| `clock.json` | `device_time`, `timezone`, `ntp_synchronized`, `ntp_detail`, `inputs.ntp[]`. |

The `inputs` keys record which collected commands fed each section. They are what you check when a value looks wrong.

## analysis.json

Written under `reports/YYYY-MM-DD/` by the report CLI. Built in `src/aion/analysis/risk_engine.py`. See [Risk engine](../systems/analysis/risk-engine.md).

Top level:

| Field | Type | Meaning |
| --- | --- | --- |
| `date`, `generated_at` | string | Day and build time. |
| `inventory_total`, `inspected_count` | int | Inventory size and devices inspected. |
| `profiles.basic`, `profiles.standard` | object | `eligible`, `succeeded`, `failed`, `skipped`, `started_at`, `finished_at`, `present`, `incomplete`, `source`. |
| `healthy_devices`, `healthy_rate` | int | Devices with no P0–P2 row, and that count / `inspected_count` as a floored percent (`null` if none inspected). LAN-159; older files have `health_score` instead. |
| `risk_level` | string | Overall P0 to P3 level. |
| `counts` | object | `fail_devices`, `alarm_devices`, `resource_high`, `ntp_unsync`, `backup_missing`, `backup_changed`, `inspected`, `ok_devices`, `parse_warning_devices`, `risk_devices`. |
| `risks[]` | array | See below. |
| `alarm_lines[]` | array | Device alarm rows: `device_id`, `hostname`, `management_ip`, `vendor`, `role`, `severity`, `code`, `alarm_kind`, `native_level`, `problem`, `sample`, `sample_full`, `repeat_count`, `deduction`, `impact`, `recommendation`, `clock_unreliable`. |
| `inspected[]` | array | See below. |
| `charts.outcome[]`, `charts.severity[]` | array | `key`, `label`, `value`. |
| `backup_summary` | string | One-line backup summary. |
| `recommendations[]` | array of string | Report recommendations. |
| `top_cpu[]`, `top_memory[]` | array | Device identity fields plus `value`. |
| `trend` | object | See below. |
| `clock_unreliable_note` | string or null | Note when device clocks cannot be trusted. |
| `parse_warnings[]` | array | `device_id`, `hostname`, `management_ip`, `vendor`, `code`, `file`, `message`. |

`risks[]` entries:

| Field | Meaning |
| --- | --- |
| `device_id`, `hostname`, `management_ip`, `vendor`, `role` | Device identity. Advice always carries host name and address. |
| `severity` | `P0` to `P3`. |
| `code` | Rule code, for example `collect_fail`. |
| `problem`, `impact`, `recommendation` | Report text. |
| `ports`, `sample`, `sample_full` | Evidence for `alarm_*` rows: the ports involved and the kept sample lines. |
| `sample_count`, `repeat_count` | `sample_count` is the summed event count; `repeat_count` is the largest per-port count. Neither changes the deduction. |
| `port_repeats` | On `alarm_port_down` rows: each port's own count as `{port, repeat_count}`, in first-seen order. The sentence names the port count, the summed events, and up to four `name×count` labels. |
| `deduction` | Points removed from the health score. |
| `trend` | `new` or `continuing`. |
| `trend_label` | Display label for `trend`. |
| `consecutive_days` | Days the risk has been present. |
| `age_label` | Display text, for example `连续 2 天`. |
| `clock_unreliable` | bool. |

`inspected[]` entries:

| Field | Meaning |
| --- | --- |
| `device_id`, `hostname`, `management_ip`, `vendor`, `role` | Identity. |
| `basic_status`, `standard_status` | `ok`, `fail`, `skipped` or null. |
| `basic_status_source`, `standard_status_source` | `summary` when taken from `summary_<profile>.json`, `meta` when it fell back to `meta_<profile>.json` because the summary file is absent. Set in `src/aion/analysis/load_day.py`. |
| `backup_present` | bool. |
| `backup_status`, `backup_status_label` | Backup state (for example `changed`) and its label. |
| `backup_previous_date` | Day the config was compared against. |
| `backup_change_summary` | Line diff summary. |
| `cpu_percent`, `memory_percent` | Current values. |
| `cpu_delta`, `memory_delta` | Change versus the previous day. |
| `risk_count`, `worst_severity` | Risk rollup for the device. |
| `parse_warning_count` | Number of parser warnings. |
| `outcome` | `risk` if the device has any risk, else `parse_warning` if it has warnings, else `ok`. |
| `clock_unreliable` | bool. |

`trend` object (from `src/aion/analysis/day_trends.py`): `available`, `previous_date`, `counts` (`new`, `continuing`, `resolved`), lists `new[]`, `continuing[]`, `resolved[]` (identity, `severity`, `code`, `port`, `problem`, `status`, `status_label`, plus `consecutive_days` and `age_label` where relevant), and `resources[]` (`cpu`, `cpu_previous`, `cpu_delta`, `memory`, `memory_previous`, `memory_delta` per device).

## registration.xlsx

Columns are the `COLUMNS` tuple in `src/aion/registration/assemble.py`. There are 20, in this order. Headers are Chinese in the file.

| # | Header | English meaning |
| --- | --- | --- |
| 1 | 设备ID | Device id |
| 2 | 主机名 | Host name |
| 3 | 管理地址 | Management address |
| 4 | 厂商 | Vendor |
| 5 | 型号 | Model |
| 6 | 角色 | Role |
| 7 | 站点/机房 | Site or room |
| 8 | 设备类型 | Device type |
| 9 | 启用 | Enabled flag |
| 10 | 当日basic | Basic status for the day |
| 11 | 当日standard | Standard status for the day |
| 12 | 配置备份 | Config backup state |
| 13 | CPU% | CPU percent |
| 14 | 内存% | Memory percent |
| 15 | 温度℃ | Max temperature |
| 16 | 电源 | Power state |
| 17 | 风险 | Risk level |
| 18 | 异常摘要 | Alert summary (cut at 80 characters) |
| 19 | 解析提示 | Parse hints |
| 20 | 备注 | Note (cut at 80 characters) |

See [Registration](../systems/registration.md).

## Cockpit SQLite index

File `data/cockpit.sqlite` under the data root. `SCHEMA_VERSION = "2"` in `src/aion/cockpit/index.py`. It is derived from the files above and can be deleted and rebuilt. A version mismatch triggers a rebuild. Never commit it.

`schema_meta`

| Column | Type | Meaning |
| --- | --- | --- |
| `key` | TEXT, primary key | For example the schema version. |
| `value` | TEXT | Value. |

`day_index` (one row per day, key `day`)

| Column | Type | Meaning |
| --- | --- | --- |
| `day` | TEXT | `YYYY-MM-DD`. |
| `data_present`, `reports_present` | INTEGER | Day directory exists under `data/` or `reports/`. |
| `basic_eligible`, `basic_attempted`, `basic_succeeded`, `basic_failed` | INTEGER, nullable | Counts from `summary_basic.json`. |
| `standard_eligible`, `standard_attempted`, `standard_succeeded`, `standard_failed` | INTEGER, nullable | Counts from `summary_standard.json`. |
| `has_analysis_json`, `has_daily_inspection_html`, `has_registration_xlsx` | INTEGER | Report file flags. |
| `rebuilt_at` | TEXT | When the row was written. |
| `inspected_count` | INTEGER | From `analysis.json`. |
| `high_risk_count` | INTEGER | Devices whose worst severity is P0, P1 or P2. |
| `info_risk_count` | INTEGER | Devices whose worst severity is P3. |
| `risk_total` | INTEGER | Devices with any risk, which is `high_risk_count` plus `info_risk_count` (device-level, not risk rows). |
| `healthy_devices`, `healthy_rate` | INTEGER | From `aion.health` (schema v3, LAN-159). |
| `analysis_risk_level` | TEXT | `risk_level`. |

`device_index` (primary key `day`, `device_id`)

| Column | Type | Meaning |
| --- | --- | --- |
| `day`, `device_id` | TEXT | Key. |
| `basic_status`, `standard_status` | TEXT | From the summary files. |
| `risk_level` | TEXT | Worst severity for the device. |
| `inspected` | TEXT | JSON object. A projection of the `inspected[]` entry: identity, statuses, `worst_severity`, backup fields, CPU and memory values and deltas, and clock fields (`clock_note`, `ntp_status`, `clock_status`, `ntp_synchronized`, `clock_unreliable`, `device_recorded_time`). Null values are dropped. |
| `risks` | TEXT | JSON array of the device's `risks[]` rows. |
| `parse_warnings` | TEXT | JSON array of the device's parse warnings. |
| `parse_warning_count` | INTEGER, default 0 | Count. |

Older databases that lack the later columns are upgraded in place with `ALTER TABLE`; see `src/aion/cockpit/index.py`. The read side is covered in [Read model](../systems/cockpit/read-model.md).

## Notes on doc and code differences

- The clock fields `clock_note`, `ntp_status`, `clock_status` and `device_recorded_time` are projected by the index but did not appear in the 2026-10-14 `analysis.json` sample. They are optional and only present when the analysis writes them.
- Section files differ by vendor. Treat the lists above as the H3C shape, and check the [vendor parser pages](../systems/parsers/index.md) before relying on a field.
